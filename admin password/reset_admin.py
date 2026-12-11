
from getpass import getpass
from database import get_connection
from utils.authentication import hash_password

username = input("Enter admin username: ").strip()

new_password = getpass("Enter new password: ")
confirm_password = getpass("Confirm new password: ")

if new_password != confirm_password:
    print("Passwords do not match!")

elif len(new_password) < 8:
    print("Password must contain at least 8 characters.")

else:
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT user_id FROM users
        WHERE username = ? AND role = 'Admin'
    """, (username,))

    admin = cursor.fetchone()

    if admin:
        password_hash = hash_password(new_password)

        cursor.execute("""
            UPDATE users
            SET password_hash = ?
            WHERE user_id = ?
        """, (password_hash, admin[0]))

        connection.commit()
        print("Admin password updated successfully!")

    else:
        print("Admin account not found.")

    connection.close()
