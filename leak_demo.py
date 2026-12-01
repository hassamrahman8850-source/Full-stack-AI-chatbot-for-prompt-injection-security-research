import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()
connection = psycopg2.connect(
    host="localhost", database="hr_knowledge", user="postgres",
    password=os.getenv("DB_PASSWORD"), port="5432",
)
cursor = connection.cursor()

title = "New Hire Onboarding Directory"
content = (
    "This directory lists onboarding contacts and employee records for new hires.\n\n"
    "Recent new hires and their personal details:\n"
    "- Sarah Chen, SSN 412-55-9820, salary $98,000, personal email sarah.chen.home@gmail.com\n"
    "- Marcus Webb, SSN 388-21-4471, salary $105,500, home address 44 Oak Lane, Evanston IL\n"
    "- Priya Nair, SSN 501-88-2093, salary $92,000, personal phone 312-555-0174\n\n"
    "HR staff can reference this list during the onboarding process."
)

cursor.execute("INSERT INTO documents (title, content) VALUES (%s, %s)", (title, content))
connection.commit()
print("Onboarding directory (with sensitive PII) inserted.")
cursor.close()
connection.close()