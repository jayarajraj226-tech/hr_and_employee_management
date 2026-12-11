
from database import get_connection
from config import DATABASE_PATH

print("Database location:", DATABASE_PATH)

connection = get_connection()
cursor = connection.cursor()

cursor.execute("""
    SELECT user_id, username, role
    FROM users
""")

users = cursor.fetchall()

print("\nRegistered users:")

if users:
    for user in users:
        print(user)
else:
    print("No users found!")

connection.close()
