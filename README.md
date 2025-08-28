# Gerenciador_de_Usuários_pfSense-Exclusao

📋 Visão Geral

Este é um software desenvolvido em Python com interface gráfica PyQt5 para gerenciamento de usuários em firewalls pfSense através de automação web. A ferramenta permite carregar uma lista de usuários a partir de arquivos Excel/CSV e executar a exclusão em massa desses usuários diretamente na interface web do pfSense.
✨ Funcionalidades Principais

    Carregamento de listas de usuários a partir de arquivos Excel (.xlsx, .xls) ou CSV

    Validação de credenciais do pfSense antes da execução

    Filtro em tempo real para buscar usuários específicos

    Seleção individual de usuários para exclusão

    Automação web completa utilizando Selenium com Firefox

    Modo headless para execução em segundo plano

    Feedback visual do status de cada exclusão

    Log detalhado de todas as operações realizadas

🛠️ Tecnologias Utilizadas

    Python 3.7+: Linguagem de programação principal

    PyQt5: Framework para interface gráfica

    Pandas: Manipulação de arquivos Excel/CSV

    Selenium WebDriver: Automação web

    Firefox GeckoDriver: Driver para navegador Firefox

    Logging: Sistema de registro de atividades

📦 Pré-requisitos
Software Necessário

    Python 3.7 ou superior

    Firefox Browser instalado

    GeckoDriver (incluído ou baixado separadamente)

Dependências Python

Instale as dependências com:
bash

pip install pandas PyQt5 selenium openpyxl xlrd

Arquivos Necessários

    geckodriver.exe deve estar na mesma pasta do executável

    Arquivos de usuários no formato Excel ou CSV com colunas "Nome" e "Usuário"

🖥️ Interface do Usuário
Campos de Entrada

    IP/Host pfSense: Endereço do firewall pfSense

    Usuário pfSense: Nome de usuário para autenticação
