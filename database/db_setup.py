
import sqlite3
import os
import pandas as pd

# Step 1: Get the main project folder
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Step 2: Set CSV file path
CSV_PATH = os.path.join(BASE_DIR, "deliveries.csv")

# Step 3: Set database folder and file path
DB_FOLDER = os.path.join(BASE_DIR, "database")
DB_PATH = os.path.join(DB_FOLDER, "ipl_data.db")

# Step 4: Create database folder if it does not exist
os.makedirs(DB_FOLDER, exist_ok=True)

# Step 5: Load IPL dataset
df = pd.read_csv(CSV_PATH)

# Step 6: Convert date column
df["date"] = pd.to_datetime(df["date"])

# Step 7: Connect to SQLite database
conn = sqlite3.connect(DB_PATH)

# Step 8: Store dataset in database table
df.to_sql("deliveries", conn, if_exists="replace", index=False)

# Step 9: Verify stored records
cursor = conn.cursor()
cursor.execute("SELECT COUNT(*) FROM deliveries")
total_records = cursor.fetchone()[0]

# Step 10: Close database connection
conn.close()

# Step 11: Display success message
print("IPL Database created successfully!")
print("Total records stored:", total_records)
print("Database file exists:", os.path.exists(DB_PATH))
print("Database path:", DB_PATH)
