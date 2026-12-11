
import os
from openai import OpenAI

# ----------------------------------
# FM MEDIA ENTERPRISES
# OpenRouter API Connection Test
# ----------------------------------

API_KEY = os.getenv("OPENROUTER_API_KEY")

if not API_KEY:
    raise ValueError("OPENROUTER_API_KEY is missing.")

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=API_KEY
)

print("\n[FM MEDIA] Connecting to OpenRouter...")

try:
    response = client.chat.completions.create(
        model="openrouter/free",
        messages=[
            {
                "role": "system",
                "content": "You are an efficient AI assistant."
            },
            {
                "role": "user",
                "content": (
                    "Confirm that you are operational. "
                    "Identify yourself as an AI model and "
                    "return a short greeting to FM Media Enterprises."
                )
            }
        ],
        max_tokens=150
    )

    print("\n[SUCCESS] OpenRouter connection established!")

    print("\nModel:", response.model)

    print("\nResponse:")
    print(response.choices[0].message.content)

    print("\n[FM MEDIA] Provider test completed.")

except Exception as e:
    print("\n[FAILED] OpenRouter request unsuccessful.")
    print("Error:", str(e))
