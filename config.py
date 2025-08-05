import os

# Azure OpenAI Configuration
config_list = [
    {
        "model": "gpt-4.1",  # Your Azure OpenAI deployment name
        "api_key": os.getenv("AZURE_OPENAI_API_KEY", "7h8aB9IMyl9BwysPY5ESE70N0dn01PXi1jqkhxDqRTE0as6lXYRtJQQJ99BGACHYHv6XJ3w3AAAAACOGAmTv"),
        "base_url": os.getenv("AZURE_OPENAI_BASE_URL", "https://ks58384-1757-resource.openai.azure.com/"),
        "api_type": "azure",
        "api_version": os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview"),
    }
]

# LLM configuration for all agents
llm_config = {
    "config_list": config_list,
    "temperature": 0.3,
    "timeout": 120,
}

# PostgreSQL connection parameters
db_config = {
    'host': 'localhost',
    'port': 5432,
    'database': 'mimic_demo',
    'user': 'postgres',
    'password': ''  # It's recommended to use environment variables for passwords
}