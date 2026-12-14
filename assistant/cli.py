"""Démo locale du dialogue, sans exécution réelle des modifications."""
import asyncio
from assistant.orchestrator import Assistant
from assistant.llm import OllamaError
from assistant.mcp_client import MCPClientError
from assistant.operator_handoff import ApprovalQueue, ApprovalError


def main():
    assistant = Assistant()
    approvals = ApprovalQueue()
    print('Assistant MLOps — tapez quit pour quitter. Les modifications sont simulées.')
    print('Synthèse :', 'Ollama' if assistant.summarize_with_llm else 'locale rapide')
    while True:
        try:
            question = input('\nVous : ').strip()
        except (EOFError, KeyboardInterrupt):
            break
        if question.lower() in {'quit', 'exit', 'q'}:
            break
        if not question:
            continue
        try:
            print("Analyse de la question et appel MCP...", flush=True)
            result = asyncio.run(assistant.ask(question))
        except KeyboardInterrupt:
            print("\nInterruption utilisateur. Fermeture du chat.")
            break
        except (OllamaError, MCPClientError, ValueError) as error:
            print('Erreur :', error)
            continue
        print('\nAssistant :', result['answer'])
        for entry in result['events']:
            print('MCP :', entry['tool'], '|', entry['status'])
        for download in result['downloads']:
            print('Lien privé temporaire (ne pas partager) :', download['url'])
        # Cette interaction est traitée par Python, jamais envoyée au LLM.
        if result['previews']:
            try:
                pending = approvals.prepare(result['previews'][0])
                print(f"\nDemande opérateur : {pending.tool} | ID : {pending.id}")
                print(f"Tapez CONFIRMER {pending.id} pour obtenir la commande opérateur, ou NON pour annuler.")
                command = approvals.resolve(input('Validation humaine : ').strip())
                if command is None:
                    print('DENIED — demande annulée. Aucune modification.')
                else:
                    print('HANDOFF_AUTHORIZED — transfert autorisé, action NON exécutée.')
                    print('Dans un terminal opérateur séparé, lancez :')
                    print(command)
                    print('Le programme opérateur refait la simulation et exige CONFIRMER.')
            except ApprovalError as error:
                print('Validation refusée :', error)
            except (EOFError, KeyboardInterrupt):
                approvals.cancel()
                print('\nDemande annulée.')
                break


if __name__ == '__main__':
    main()
