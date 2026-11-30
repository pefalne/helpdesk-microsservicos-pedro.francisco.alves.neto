"""Código comum a todos os serviços do HelpDesk.

Cada serviço é um projeto próprio, mas a forma de conferir o token, os
cabeçalhos de segurança e o formato dos erros precisam ser iguais em todos.
Por isso esse código fica num pacote pequeno, instalado em cada imagem.
Ele não acessa banco nenhum e não conhece as regras de negócio de ninguém.
"""
