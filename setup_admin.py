
from getpass import getpass
from utils.authentication import create_user


def setup_admin():

    print("\n===== WorkForce Pro Admin Setup =====")

    username = input("Enter admin username: ").strip()

    password = getpass("Enter admin password: ")
    confirm_password = getpass("Confirm admin password: ")

    if password != confirm_password:
        print("Passwords do not match!")
        return

    try:
        create_user(username, password, "Admin")

        print("\nAdmin account created successfully!")

    except ValueError as error:
        print(f"Error: {error}")


if __name__ == "__main__":
    setup_admin()
