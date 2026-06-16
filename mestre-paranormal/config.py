"""
Configurações globais do bot — lê variáveis de ambiente
"""

import os
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))

# Token do bot Discord
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")

# Chave da API Gemini (gratuita)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# Modelo Gemini a utilizar
GEMINI_MODEL = "gemini-2.5-flash-lite"

# Cor padrão dos embeds (vermelho escuro)
COR_EMBED = 0x8B0000

# Prefixo do footer
FOOTER_TEXT = "Ordem Paranormal | Mestre Paranormal"

# Valida as variáveis obrigatórias
if not DISCORD_TOKEN:
    raise ValueError(
        "❌ DISCORD_TOKEN não encontrado nas variáveis de ambiente!")
if not GEMINI_API_KEY:
    raise ValueError(
        "❌ GEMINI_API_KEY não encontrado nas variáveis de ambiente!")
