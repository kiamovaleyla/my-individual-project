import argparse
import csv
import getpass
from accounts import ACCOUNTS_FILE, hash_password

parser = argparse.ArgumentParser()
parser.add_argument("username")
args = parser.parse_args()
username = args.username.strip()
if not username:
    parser.error("Имя не должно быть пустым.")
password = getpass.getpass("Пароль (не менее 8 символов): ")
if len(password) < 8 or password != getpass.getpass("Повторите пароль: "):
    parser.error("Пароли не совпадают или пароль слишком короткий.")
with open(ACCOUNTS_FILE, encoding="utf-8", newline="") as f:
    users = {row["username"]: row["password_hash"] for row in csv.DictReader(f)}
users[username] = hash_password(password)
with open(ACCOUNTS_FILE, "w", encoding="utf-8", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["username", "password_hash"])
    writer.writerows(users.items())
print("Пользователь сохранён.")
