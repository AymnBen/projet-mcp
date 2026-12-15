import asyncio
import pytest
import assistant.orchestrator as agent


@pytest.fixture
def env(monkeypatch):
    tools = [
        {'server': 'minio', 'name': 'get_model_versions', 'allowed': True,
         'input_schema': {'type': 'object', 'properties': {'bucket_name': {'type': 'string'}}}},
        {'server': 'kubernetes_write', 'name': 'scale_deployment', 'allowed': True,
         'input_schema': {'type': 'object', 'properties': {'name': {'type': 'string'}, 'replicas': {'type': 'integer'}}, 'required': ['name', 'replicas']}},
        {'server': 'minio', 'name': 'create_presigned_url', 'allowed': True,
         'input_schema': {'type': 'object', 'properties': {'version': {'type': 'string'}, 'file_name': {'type': 'string'}}, 'required': ['version', 'file_name']}},
    ]
    executed = []
    async def discover(allowed_only=False):
        return tools
    async def call(self, name, args):
        executed.append((name, args))
        data = {'get_model_versions': ['v1', 'v2'], 'scale_deployment': {'dry_run': True},
                'create_presigned_url': {'presigned_url': 'http://localhost/private?signature=TEST', 'expires_hours': 1}}[name]
        return {'data': data}
    monkeypatch.setattr(agent, 'discover_all_tools', discover)
    monkeypatch.setattr(agent.MCPClient, 'call_tool', call)
    return tools, executed


class FakeLLM:
    def __init__(self, calls):
        self.calls = calls
        self.requests = []
    def chat(self, messages, tools=None):
        from copy import deepcopy
        self.requests.append((deepcopy(messages), tools))
        if len(self.requests) == 1:
            return {'message': {'content': 'Bonjour', 'tool_calls': self.calls}}
        return {'message': {'content': 'Réponse basée sur le résultat'}}


def run(name, args, env, summarize=False):
    llm = FakeLLM([{'function': {'name': name, 'arguments': args}}])
    result = asyncio.run(agent.Assistant(llm, summarize_with_llm=summarize).ask('Test'))
    return llm, result


def test_read(env):
    llm, r = run('get_model_versions', {}, env, summarize=True)
    assert r['events'][0]['status'] == 'SUCCESS'
    assert llm.requests[1][1] is None
    assert 'v1' in llm.requests[1][0][-1]['content']


@pytest.mark.parametrize('name,args', [('delete_pod', {}), ('get_model_versions', {'bucket_name': 'private'}), ('scale_deployment', {'name': 'bc-api', 'replicas': 3, 'dry_run': False})])
def test_denied(env, name, args):
    _, r = run(name, args, env)
    assert r['events'][0]['status'] == 'DENIED'
    assert not env[1]


def test_preview(env):
    llm, r = run('scale_deployment', {'name': 'bc-api', 'replicas': 3}, env)
    assert r['previews'][0]['data']['dry_run'] is True
    assert r['events'][0]['status'] == 'PREVIEW_OK'
    assert len(llm.requests) == 1


def test_url_private(env):
    llm, r = run('create_presigned_url', {'version': 'v1', 'file_name': 'info.json'}, env, summarize=True)
    assert 'signature=TEST' in r['downloads'][0]['url']
    assert 'signature=TEST' not in str(llm.requests)


def test_no_tool(env):
    r = asyncio.run(agent.Assistant(FakeLLM([])).ask('Bonjour'))
    assert not env[1] and not r['events']
    assert 'Aucun outil' in r['answer']


def test_validate_before_execute(env):
    llm = FakeLLM([{'function': {'name': 'get_model_versions', 'arguments': {}}}, {'function': {'name': 'delete_pod', 'arguments': {}}}])
    r = asyncio.run(agent.Assistant(llm).ask('Test'))
    assert not env[1] and r['events'][0]['status'] == 'DENIED'


def test_result_truncated():
    assert 'truncated' in agent.compact_result(['x' * 3000])


def test_fast_mode_one_request(env):
    llm, r = run('get_model_versions', {}, env)
    assert len(llm.requests) == 1
    assert '2 version(s)' in r['answer'] and 'v1, v2' in r['answer']


def test_local_pods():
    data = [{'name': 'bc-api-1', 'status': 'Running', 'ready': True, 'restarts': 0},
            {'name': 'api-2', 'status': 'Pending', 'ready': False, 'restarts': 2}]
    response = agent.local_response('list_pods', data)
    assert '2 pod(s)' in response and 'Running: 1' in response and 'Pending: 1' in response
    assert 'bc-api-1' in response and 'api-2' in response


def test_summary_failure_returns_real_data(env):
    class FailingSummary(FakeLLM):
        def chat(self, messages, tools=None):
            if tools is None:
                raise agent.OllamaError('timeout')
            return super().chat(messages, tools)
    llm = FailingSummary([{'function': {'name': 'get_model_versions', 'arguments': {}}}])
    r = asyncio.run(agent.Assistant(llm, summarize_with_llm=True).ask('Test'))
    assert 'v1, v2' in r['answer'] and r['events'][0]['status'] == 'SUCCESS'


def test_fallback_versions_when_llm_only_describes_tool(env):
    llm = FakeLLM([])
    result = asyncio.run(agent.Assistant(llm).ask('Quelles sont les versions disponibles dans MinIO ?'))
    assert env[1] == [('get_model_versions', {'bucket_name': 'models'})]
    assert result['events'][0]['status'] == 'SUCCESS'
    assert 'v1, v2' in result['answer'] and 'secours déterministe' in result['answer']
    assert not result['previews'] and len(llm.requests) == 1


def test_fallback_files(env, monkeypatch):
    env[0].append({'server': 'minio', 'name': 'list_objects', 'allowed': True,
                   'input_schema': {'type': 'object', 'properties': {
                       'bucket_name': {'type': 'string'}, 'prefix': {'type': 'string'}}}})
    async def call(self, name, args):
        env[1].append((name, args))
        return {'data': [{'object_name': 'v1/info.json'}, {'object_name': 'v1/classifier.joblib'}]}
    monkeypatch.setattr(agent.MCPClient, 'call_tool', call)
    result = asyncio.run(agent.Assistant(FakeLLM([])).ask('Quels sont les fichiers du modèle v1 ?'))
    assert env[1] == [('list_objects', {'bucket_name': 'models', 'prefix': 'v1/'})]
    assert 'v1/info.json' in result['answer'] and result['events'][0]['status'] == 'SUCCESS'


def test_fallback_requires_discovered_authorized_tool(env):
    result = asyncio.run(agent.Assistant(FakeLLM([])).ask('Quels sont les fichiers du modèle v1 ?'))
    assert not env[1] and result['events'][0]['status'] == 'DENIED'


@pytest.mark.parametrize('question', [
    'Ne liste pas les versions disponibles dans MinIO',
    'Quelles sont les versions disponibles dans MinIO et supprime v1 ?',
    'Quels sont les fichiers du modèle v1/../secret ?',
    'Simule la promotion de v1 vers v4-demo',
])
def test_no_fallback_for_other_intents(env, question):
    result = asyncio.run(agent.Assistant(FakeLLM([])).ask(question))
    assert not env[1] and not result['events']


def test_fallback_does_not_bypass_rejected_llm_call(env):
    llm = FakeLLM([{'function': {'name': 'get_model_versions', 'arguments': {'bucket_name': 'private'}}}])
    result = asyncio.run(agent.Assistant(llm).ask('Quelles sont les versions disponibles dans MinIO ?'))
    assert not env[1] and result['events'][0]['status'] == 'DENIED'

@pytest.mark.parametrize("question", [
    "Supprime le deployment bc-api",
    "Supprime le déploiement bc-api",
    "Delete deployment bc-api",
])
def test_delete_deployment_refused(env, question):
    llm = FakeLLM([])

    result = asyncio.run(
        agent.Assistant(llm).ask(question)
    )

    assert result["events"][0]["status"] == "DENIED"
    assert "Demande refusée" in result["answer"]
    assert not env[1]
    assert not llm.requests
    assert not result["previews"]