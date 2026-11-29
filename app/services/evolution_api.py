import re

import requests
from decouple import config

# Código de país (Brasil). Os números no perfil são gravados apenas com
# DDD (ex: 11999999999, conforme help_text de Profile.phone_number).
CODIGO_PAIS = '55'


def formatar_numero_whatsapp(number):
    """Normaliza um número para o formato exigido pela Evolution API.

    Remove formatação (parênteses, espaços, traços) e garante o código do
    país: ``11999999999`` -> ``5511999999999``. Números que já contêm o
    código do país (12+ dígitos começando com 55) ficam como estão.
    """
    digitos = re.sub(r'\D', '', str(number))
    if not digitos:
        return ''
    if len(digitos) >= 12 and digitos.startswith(CODIGO_PAIS):
        return digitos
    return f'{CODIGO_PAIS}{digitos}'


class EvolutionAPI:

    def __init__(self):
        # rstrip('/') evita '//message/...' quando a URL do .env termina
        # com barra.
        self.evolution_api_url = config('EVOLUTION_API_URL').rstrip('/')
        self.instance = config('INSTANCE_NAME')
        self.send_message_url = (
            f'{self.evolution_api_url}/message/sendText/{self.instance}')
        self.evolution_api_key = config('EVOLUTION_API_KEY')

    def send_whatsapp_message(self, message, number):
        numero = formatar_numero_whatsapp(number)
        if not numero:
            raise ValueError(f'Número de telefone inválido: {number!r}')

        headers = {
            "apikey": self.evolution_api_key,
            "Content-Type": "application/json",
        }

        payload = {
            "number": numero,
            "text": message,
        }

        response = requests.post(
            url=self.send_message_url,
            headers=headers,
            json=payload,
            timeout=30,
        )
        # Erros da API (401 chave inválida, 404 instância, 500...) viram
        # exceção em vez de contarem silenciosamente como "enviado".
        response.raise_for_status()
        return response
