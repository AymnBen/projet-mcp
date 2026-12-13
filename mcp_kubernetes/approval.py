def request_confirmation(action, parameters):

    print("\n=== CONFIRMATION HUMAINE ===")
    print("Action :", action)

    for key, value in parameters.items():
        print(f"{key} : {value}")

    answer = input(
        "\nTapez CONFIRMER pour autoriser l'action : "
    )

    return answer.strip() == "CONFIRMER"