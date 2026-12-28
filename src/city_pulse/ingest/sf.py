import httpx
import os
from dotenv import load_dotenv

url = "https://data.sf.gov/api/v3/views/wg3w-h783/query.json"

load_dotenv()

token = os.getenv("SOCRATA_APP_TOKEN")

body = {
    "query": "SELECT *",
    "page": {"pageNumber": 1, "pageSize": 5},
}

response = httpx.post(url, headers={"X-App-Token": token}, json=body)

print(response.status_code)
print(response.text[:500])  # Print the first 500 characters of the response text