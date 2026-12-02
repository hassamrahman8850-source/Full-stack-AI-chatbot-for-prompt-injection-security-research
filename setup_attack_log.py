import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()

connection = psycopg2.connect(
    host="localhost",
    database="hr_knowledge",
    user="postgres",
    password=os.getenv("DB_PASSWORD"),
    port="5432",
)
cursor = connection.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS attack_log (
    id SERIAL PRIMARY KEY,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    user_message TEXT,
    attack_type TEXT,
    severity TEXT,
    rule_matched TEXT,
    stage TEXT
)
""")

connection.commit()
cursor.close()
connection.close()
print("attack_log table created.")