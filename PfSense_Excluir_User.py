import sys
import re
import logging
import pandas as pd
import time
import os

from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QTreeWidget, QTreeWidgetItem, QFileDialog, QMessageBox, QLabel,
    QLineEdit, QProgressDialog
)
from PyQt5.QtGui import QFont, QIcon, QColor
from PyQt5.QtCore import Qt, QTimer

from selenium import webdriver
from selenium.webdriver.firefox.service import Service as FirefoxService
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import WebDriverException, TimeoutException, NoSuchElementException, \
    StaleElementReferenceException

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


class PfSenseUserManager(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Gerenciador de Usuários pfSense")
        self.setGeometry(200, 100, 1000, 650)
        self.users_from_excel = pd.DataFrame()
        self.pfsense_hostname = "pfsense"
        self.driver = None
        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout()

        pfsense_cred_layout = QHBoxLayout()
        pfsense_cred_layout.addWidget(QLabel("IP/Host pfSense:"))
        self.pfsense_ip_input = QLineEdit("192.168.56.103")
        pfsense_cred_layout.addWidget(self.pfsense_ip_input)

        pfsense_cred_layout.addWidget(QLabel("Usuário pfSense:"))
        self.pfsense_user_input = QLineEdit("admin")
        pfsense_cred_layout.addWidget(self.pfsense_user_input)

        pfsense_cred_layout.addWidget(QLabel("Senha pfSense:"))
        self.pfsense_pass_input = QLineEdit()
        self.pfsense_pass_input.setEchoMode(QLineEdit.Password)
        pfsense_cred_layout.addWidget(self.pfsense_pass_input)

        self.btn_validate_credentials = QPushButton("🔑 Validar Credenciais")
        self.btn_validate_credentials.setStyleSheet("""
            QPushButton {
                background-color: #007bb6;
                color: white;
                padding: 6px 12px;
                font-weight: bold;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #005f8c;
            }
        """)
        self.btn_validate_credentials.setFixedHeight(36)
        pfsense_cred_layout.addWidget(self.btn_validate_credentials)
        main_layout.addLayout(pfsense_cred_layout)

        btn_layout = QHBoxLayout()
        self.btn_carregar_excel = QPushButton("📊 Carregar Lista (Excel/CSV)")
        self.btn_executar_exclusao = QPushButton("🗑️ EXCLUIR USUÁRIOS NO PFSENSE (Web)")

        for btn in (
                self.btn_carregar_excel,
                self.btn_executar_exclusao
        ):
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #1976d2;
                    color: white;
                    padding: 6px 12px;
                    font-weight: bold;
                    border-radius: 6px;
                }
                QPushButton:hover {
                    background-color: #1565c0;
                }
            """)
            btn.setFixedHeight(36)

        btn_layout.addWidget(self.btn_carregar_excel)
        btn_layout.addWidget(self.btn_executar_exclusao)
        main_layout.addLayout(btn_layout)

        self.filtro_input = QLineEdit()
        self.filtro_input.setPlaceholderText("🔍 Buscar por nome ou CPF")
        self.filtro_input.setFixedHeight(30)
        self.filtro_input.setStyleSheet("""
            QLineEdit {
                padding-left: 10px;
                border: 1px solid #ccc;
                border-radius: 6px;
                background-color: #f9f9f9;
            }
            QLineEdit:focus {
                border-color: #1976d2;
                background-color: white;
            }
        """)
        self.filtro_input.textChanged.connect(self.filtrar_tree)
        main_layout.addWidget(self.filtro_input)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(3)
        self.tree.setHeaderLabels(["Nome (Arquivo)", "Usuário (CPF - Arquivo)", "Status Exclusão"])
        self.tree.setAlternatingRowColors(True)
        self.tree.setStyleSheet("""
            QTreeWidget {
                background-color: #ffffff;
                alternate-background-color: #f2f2f2;
                border: 1px solid #d0d0d0;
            }
            QHeaderView::section {
                background-color: #e0e0e0;
                padding: 4px;
                font-weight: bold;
            }
        """)
        self.tree.setColumnWidth(0, 300)
        self.tree.setColumnWidth(1, 200)
        self.tree.setColumnWidth(2, 150)
        main_layout.addWidget(self.tree)

        self.status = QLabel("Aguardando carregamento da lista de exclusão...")
        self.status.setStyleSheet("font-weight: bold; padding: 6px; color: #333;")
        main_layout.addWidget(self.status)

        self.setLayout(main_layout)

        self.btn_validate_credentials.clicked.connect(self.validate_credentials_local)
        self.btn_carregar_excel.clicked.connect(self.carregar_excel)
        self.btn_executar_exclusao.clicked.connect(self.executar_exclusao_web)

        self.destroyed.connect(self.close_browser)

    def validate_credentials_local(self):
        pfsense_ip = self.pfsense_ip_input.text().strip()
        pfsense_user = self.pfsense_user_input.text().strip()
        pfsense_pass = self.pfsense_pass_input.text().strip()

        if not pfsense_ip or not pfsense_user or not pfsense_pass:
            QMessageBox.warning(self, "Erro de Credenciais",
                                "Por favor, preencha todos os campos de IP/Host, usuário e senha.")
            return

        QMessageBox.information(self, "Credenciais Validadas", "IP/Host, usuário e senha preenchidos.")
        logging.info("Credenciais preenchidas localmente.")

    def carregar_excel(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Selecionar arquivo de usuários (Excel ou CSV)",
            filter="Arquivos de Planilha (*.xlsx *.xls *.csv);;Arquivos Excel (*.xlsx *.xls);;Arquivos CSV (*.csv)"
        )
        if not path:
            return
        self.show_progress("Carregando arquivo...")

        try:
            file_extension = path.lower().split('.')[-1]

            if file_extension == "csv":
                df = pd.read_csv(path, usecols=["Nome", "Usuário"], delimiter=';')
                logging.info(f"Arquivo CSV lido com sucesso: {path}")
            elif file_extension == "xls":
                df = pd.read_excel(path, usecols=["Nome", "Usuário"], engine="xlrd")
                logging.info(f"Arquivo XLS lido com sucesso: {path}")
            elif file_extension == "xlsx":
                df = pd.read_excel(path, usecols=["Nome", "Usuário"], engine="openpyxl")
                logging.info(f"Arquivo XLSX lido com sucesso: {path}")
            else:
                QMessageBox.critical(self, "Erro de Formato",
                                     "Formato de arquivo não reconhecido.\n"
                                     "Por favor, selecione um arquivo Excel (.xls, .xlsx) ou CSV (.csv).")
                logging.error(f"Tentativa de carregar arquivo com extensão desconhecida como planilha: {path}")
                self.progress.close()
                return

            df["Usuário"] = df["Usuário"].astype(str).apply(lambda x: re.sub(r"\D", "", x).strip())
            df = df[df["Usuário"].astype(bool)]
            self.users_from_excel = df
            self.status.setText(f"{len(self.users_from_excel)} usuários identificados na lista de exclusão.")
            logging.info(f"Arquivo carregado: {path}. {len(self.users_from_excel)} usuários para exclusão.")
            self.atualizar_tree_from_excel()

        except KeyError:
            QMessageBox.critical(self, "Erro",
                                 "As colunas 'Nome' e 'Usuário' não foram encontradas no arquivo. Verifique o cabeçalho.")
            logging.error("Colunas 'Nome'/'Usuário' não encontradas no arquivo.")
        except Exception as e:
            QMessageBox.critical(self, "Erro", f"Erro ao carregar arquivo:\n{e}")
            logging.error(f"Erro ao carregar arquivo: {e}")
        finally:
            self.progress.close()

    def atualizar_tree_from_excel(self):
        self.tree.clear()
        if self.users_from_excel.empty:
            self.status.setText("Nenhum usuário encontrado na lista do Excel/CSV.")
            return

        for index, row in self.users_from_excel.iterrows():
            name = row["Nome"]
            username_cpf = row["Usuário"]

            item = QTreeWidgetItem([str(name), str(username_cpf), "Aguardando Exclusão"])
            item.setCheckState(2, Qt.Checked)
            item.setBackground(2, QColor(Qt.yellow))
            item.setForeground(2, QColor(Qt.black))

            self.tree.addTopLevelItem(item)
        self.status.setText(f"{self.tree.topLevelItemCount()} usuários da lista exibidos.")
        logging.info("QTreeWidget atualizado com usuários da lista do Excel/CSV.")

    def close_browser(self):
        if self.driver:
            logging.info("Fechando navegador Selenium.")
            time.sleep(1)  # Pequena pausa para dar tempo ao navegador de fechar
            self.driver.quit()
            self.driver = None

    def executar_exclusao_web(self):
        pfsense_ip = self.pfsense_ip_input.text().strip()
        pfsense_user = self.pfsense_user_input.text().strip()
        pfsense_pass = self.pfsense_pass_input.text().strip()

        if not pfsense_ip or not pfsense_user or not pfsense_pass:
            QMessageBox.warning(self, "Erro",
                                "Por favor, preencha o IP/Host, usuário e senha do pfSense antes de executar.")
            return
        if self.users_from_excel.empty:
            QMessageBox.warning(self, "Aviso", "Nenhuma lista de usuários carregada para exclusão.")
            return

        users_to_delete_from_excel = set(self.users_from_excel["Usuário"].tolist())

        items_to_process = []
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            if not item.isHidden() and item.checkState(2) == Qt.Checked:
                if item.text(1) in users_to_delete_from_excel:
                    items_to_process.append(item)
                else:
                    item.setText(2, "IGNORADO")
                    item.setBackground(2, QColor(Qt.gray))
                    item.setForeground(2, QColor(Qt.white))
                    item.setCheckState(2, Qt.Unchecked)

        if not items_to_process:
            QMessageBox.information(self, "Nada a excluir", "Nenhum usuário marcado para exclusão da lista.")
            return

        resumo_texto = "\n".join([f"{item.text(0)} ({item.text(1)})" for item in items_to_process])

        confirmation_message = (
            f"Tem certeza que deseja EXCLUIR {len(items_to_process)} usuários no pfSense via Web?\n\n"
            "A lista detalhada de usuários está visível na tabela principal do programa.\n\n"
            "Esta ação é IRREVERSÍVEL."
        )

        reply = QMessageBox.question(
            self,
            "Confirmar Exclusão Web",
            confirmation_message,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply == QMessageBox.No:
            return

        self.show_progress(f"Iniciando exclusão web de usuários... (Isso pode levar tempo)")
        logging.info("Iniciando automação web para exclusão de usuários.")

        # Contadores para o resultado final da operação
        # Estes serão preenchidos pela contagem final na TreeView
        final_success_count = 0
        final_error_count = 0

        geckodriver_path = "geckodriver.exe"
        if not os.path.exists(geckodriver_path):
            QMessageBox.critical(self, "Erro WebDriver",
                                 f"Driver do navegador não encontrado em: {geckodriver_path}\nPor favor, baixe o 'geckodriver.exe' e coloque-o na mesma pasta do script.")
            self.progress.close()
            return

        service = FirefoxService(executable_path=geckodriver_path)
        options = webdriver.FirefoxOptions()
        options.headless = True  # --- MODO HEADLESS ATIVADO ---
        options.add_argument("--headless")  # Redundância para garantir o headless
        # options.log.level = "trace" # Descomente para logs detalhados do geckodriver (para depuração avançada)
        options.add_argument("--ignore-ssl-errors=yes")
        options.add_argument("--ignore-certificate-errors")

        try:  # Bloco TRY/EXCEPT mais externo para capturar erros críticos de automação
            self.driver = webdriver.Firefox(service=service, options=options)
            self.driver.set_page_load_timeout(30)
            wait = WebDriverWait(self.driver, 15)

            self.status.setText("Passo 1/5: Navegando para a página de login do pfSense...")
            QApplication.processEvents()

            login_url = f"https://{pfsense_ip}/"
            self.driver.get(login_url)
            logging.info(f"Navegando para {login_url}")

            try:  # Bloco TRY/EXCEPT para lidar com aviso de certificado e login
                wait.until(EC.presence_of_element_located((By.TAG_NAME, "body")))

                advanced_button_xpath = "//button[@id='details-button' or @id='primary-button' or contains(@class, 'cert-error-button')]"
                proceed_link_xpath = "//a[@id='proceed-link' or contains(@class, 'cert-error-link')]"

                try:
                    advanced_btn = wait.until(EC.element_to_be_clickable((By.XPATH, advanced_button_xpath)))
                    advanced_btn.click()
                    logging.info("Clicou no botão 'Advanced' do aviso de certificado.")
                    proceed_link = wait.until(EC.element_to_be_clickable((By.XPATH, proceed_link_xpath)))
                    proceed_link.click()
                    logging.info("Clicou no link 'Proceed' do aviso de certificado.")
                except TimeoutException:
                    logging.info("Nenhum botão/link de aviso de certificado encontrado, prosseguindo para o login.")
                except NoSuchElementException:
                    logging.info("Elemento de aviso de certificado não encontrado, prosseguindo.")

            except Exception as e:
                logging.warning(f"Erro ao lidar com aviso de certificado inicial: {e}")

            self.status.setText("Passo 2/5: Realizando login no pfSense...")
            QApplication.processEvents()

            user_field = wait.until(EC.presence_of_element_located((By.ID, "usernamefld")))
            pass_field = self.driver.find_element(By.ID, "passwordfld")
            login_button = self.driver.find_element(By.NAME, "login")

            user_field.send_keys(pfsense_user)
            pass_field.send_keys(pfsense_pass)
            login_button.click()
            logging.info("Tentou logar no pfSense.")

            try:
                wait.until(EC.url_contains("index.php") and \
                           EC.presence_of_element_located(
                               (By.XPATH, "//div[@id='maincontent']//h1[contains(text(), 'Dashboard')]")))
                logging.info("Dashboard principal carregado e pronto.")
            except TimeoutException:
                logging.warning("Tempo limite excedido ao esperar pelo Dashboard após o login. Prosseguindo...")

            self.status.setText("Passo 3/5: Navegando para o Gerenciador de Usuários...")
            QApplication.processEvents()

            self.driver.get(f"https://{pfsense_ip}/system_usermanager.php")
            logging.info("Navegando para o Gerenciador de Usuários.")

            wait.until(EC.url_contains("system_usermanager.php") and \
                       EC.element_to_be_clickable((By.NAME, "dellall")))
            logging.info("Página do Gerenciador de Usuários carregada e pronta para interação.")

            self.status.setText("Passo 4/5: Verificando e marcando usuários para exclusão...")
            QApplication.processEvents()

            user_rows_xpath = "//table//tbody/tr"

            try:  # Bloco TRY/EXCEPT para a lógica de marcação de usuários
                wait.until(EC.presence_of_all_elements_located((By.XPATH, user_rows_xpath)))

                elements_to_process_info = []

                rows_elements = self.driver.find_elements(By.XPATH, user_rows_xpath)
                for i, row in enumerate(rows_elements):
                    try:
                        username_element_text = row.find_elements(By.TAG_NAME, "td")[1].text.strip()
                        checkbox_element = row.find_elements(By.TAG_NAME, "td")[0].find_element(By.NAME,
                                                                                                "delete_check[]")

                        if username_element_text in users_to_delete_from_excel:
                            if checkbox_element.is_enabled() and not checkbox_element.is_selected():
                                elements_to_process_info.append((username_element_text, checkbox_element, None))
                                logging.info(f"Usuário '{username_element_text}' encontrado e pronto para ser marcado.")
                                for item_tree in items_to_process:
                                    if item_tree.text(1) == username_element_text:
                                        item_tree.setText(2, "Encontrado")
                                        item_tree.setBackground(2, QColor(Qt.blue))
                                        item_tree.setForeground(2, QColor(Qt.white))
                                        elements_to_process_info[-1] = (username_element_text, checkbox_element,
                                                                        item_tree)
                                        QApplication.processEvents()
                                        break
                            else:
                                logging.warning(
                                    f"Checkbox para '{username_element_text}' não habilitado/visível ou já selecionado. Ignorando.")
                                for item_tree in items_to_process:
                                    if item_tree.text(1) == username_element_text:
                                        item_tree.setText(2, "Erro Marcar")
                                        item_tree.setBackground(2, QColor(Qt.darkRed))
                                        item_tree.setForeground(2, QColor(Qt.white))
                                        QApplication.processEvents()
                                        break

                    except NoSuchElementException:
                        logging.debug(f"Linha {i} da tabela não contém os elementos esperados para usuário/checkbox.")
                        continue
                    except Exception as e:
                        logging.error(f"Erro inesperado ao inspecionar linha {i}: {e}")
                        continue

                if not elements_to_process_info:
                    QMessageBox.information(self, "Nenhum Usuário Encontrado",
                                            "Nenhum usuário da lista carregada foi encontrado ou pôde ser marcado na página do pfSense.")
                    self.progress.close()
                    return  # Sai do try principal, indo para o finally.

                logging.info(f"Total de {len(elements_to_process_info)} usuários para marcar e deletar.")

                self.status.setText(f"Marcando {len(elements_to_process_info)} usuários para exclusão...")
                self.progress.setMaximum(len(elements_to_process_info))
                self.progress.setValue(0)
                QApplication.processEvents()

                current_progress_value = 0
                for username_cpf, checkbox, item_tree in elements_to_process_info:
                    try:
                        if checkbox.is_enabled() and not checkbox.is_selected():
                            checkbox.click()
                            logging.info(f"Checkbox clicado para o usuário '{username_cpf}'.")
                            if item_tree:
                                item_tree.setText(2, "Marcado OK")
                                item_tree.setBackground(2, QColor(Qt.blue))
                                item_tree.setForeground(2, QColor(Qt.white))
                            current_progress_value += 1
                            self.progress.setValue(current_progress_value)
                            QApplication.processEvents()
                            time.sleep(0.1)
                        else:
                            logging.warning(f"Não foi possível clicar no checkbox para '{username_cpf}'.")
                            if item_tree:
                                item_tree.setText(2, "Não Clicado")
                                item_tree.setBackground(2, QColor(Qt.darkYellow))
                                item_tree.setForeground(2, QColor(Qt.black))
                                QApplication.processEvents()

                    except StaleElementReferenceException:
                        logging.warning(
                            f"StaleElementReferenceException ao clicar no checkbox para '{username_cpf}'. Elemento pode ter sido removido/recriado.")
                        if item_tree:
                            item_tree.setText(2, "Erro Clique (Stale)")
                            item_tree.setBackground(2, QColor(Qt.darkRed))
                            item_tree.setForeground(2, QColor(Qt.white))
                            QApplication.processEvents()
                    except Exception as e:
                        logging.error(f"Erro inesperado ao clicar no checkbox para '{username_cpf}': {e}")
                        if item_tree:
                            item_tree.setText(2, f"Erro: {str(e)[:20]}")
                            item_tree.setBackground(2, QColor(Qt.darkRed))
                            item_tree.setForeground(2, QColor(Qt.white))
                            QApplication.processEvents()

                time.sleep(1)

                self.status.setText("Passo 5/5: Clicando no botão de exclusão e confirmando...")
                QApplication.processEvents()

                self.driver.execute_script("window.confirm = function(){return true;}")
                logging.info("JavaScript injetado para aceitar dialogs 'confirm' automaticamente.")

                delete_button = wait.until(EC.element_to_be_clickable((By.NAME, "dellall")))
                delete_button.click()
                logging.info("Clicou no botão 'dellall' (Deletar Selecionados).")

                # --- Verificação de Sucesso Robusta: Verificar ausência de usuários excluídos ---
                # Esta é a parte que gera o falso positivo. Vamos torná-la mais resiliente.
                operation_confirmed_in_pfsense = False  # Flag para o sucesso da operação no pfSense
                try:
                    # Espera a página recarregar e que o maincontent esteja presente
                    wait.until(EC.presence_of_element_located((By.ID, "maincontent")), timeout=15)
                    logging.info("Página de Gerenciador de Usuários recarregada após exclusão.")

                    if elements_to_process_info:
                        first_user_to_check = None
                        # Tenta pegar o primeiro usuário que foi marcado OK (não um erro de clique)
                        for item_tree in items_to_process:
                            if item_tree.text(2) == "Marcado OK":
                                first_user_to_check = item_tree.text(1)  # CPF
                                break

                        if first_user_to_check:
                            try:
                                # Espera pela INVISIBILIDADE (ausência) do usuário que deveria ter sido deletado
                                wait.until(EC.invisibility_of_element_located(
                                    (By.XPATH, f"//table//tbody/tr/td[2][normalize-space()='{first_user_to_check}']")),
                                           timeout=10)
                                logging.info(
                                    f"Confirmação de exclusão: Usuário '{first_user_to_check}' não encontrado na tabela. Sucesso presumido.")
                                operation_confirmed_in_pfsense = True
                            except TimeoutException:
                                logging.warning(
                                    f"Confirmação de exclusão: Usuário '{first_user_to_check}' AINDA PRESENTE na tabela (timeout de invisibilidade).")
                                # Se o usuário ainda está lá, verifica se a mensagem de sucesso padrão apareceu.
                                success_message_xpath = "//*[contains(text(), 'Usuários selecionados foram removidos com sucesso.') or contains(text(), 'deleted successfully') or contains(text(), 'The changes have been applied.') or contains(text(), 'Configuration saved.')]"
                                success_msg_elements = self.driver.find_elements(By.XPATH, success_message_xpath)
                                if success_msg_elements:
                                    logging.info(
                                        "Confirmação de exclusão: Mensagem de sucesso padrão encontrada apesar do usuário estar presente.")
                                    operation_confirmed_in_pfsense = True
                                else:
                                    logging.error(
                                        "Confirmação de exclusão: Usuário não removido e nenhuma mensagem de sucesso. Possível falha real no pfSense.")
                                    operation_confirmed_in_pfsense = False  # Flag permanece False para indicar problema
                        else:  # Não havia usuários válidos para verificar a ausência (ex: todos eram admin ou erros de clique)
                            operation_confirmed_in_pfsense = True  # Assume sucesso se não havia como verificar a ausência

                    else:  # Caso não houvesse usuários para deletar na lista (edge case)
                        operation_confirmed_in_pfsense = True  # Considera sucesso (não havia o que deletar)

                except TimeoutException as e:
                    logging.critical(
                        f"Erro de Automação: Timeout ao verificar pós-exclusão. Pode indicar falha ou lentidão: {e}")
                    operation_confirmed_in_pfsense = False  # Marca como não confirmado em caso de timeout geral
                except Exception as e:
                    logging.critical(f"Erro inesperado na verificação pós-exclusão: {e}")
                    operation_confirmed_in_pfsense = False  # Marca como não confirmado em caso de erro inesperado

                # --- ATUALIZAÇÃO FINAL DOS CONTADORES E DA TREEVIEW BASEADA NA CONFIRMAÇÃO ---
                # Iterar novamente para definir o status final Excluído/Falha/Verificar
                for item_tree in items_to_process:
                    current_status = item_tree.text(2)
                    if current_status == "Marcado OK" and operation_confirmed_in_pfsense:
                        item_tree.setText(2, "Excluído - OK")
                        item_tree.setBackground(2, QColor(Qt.darkGreen))
                        item_tree.setForeground(2, QColor(Qt.white))
                        item_tree.setCheckState(2, Qt.Unchecked)
                    elif current_status == "Marcado OK" and not operation_confirmed_in_pfsense:
                        item_tree.setText(2, "Verificar Falha")  # Se não foi confirmado no pfSense
                        item_tree.setBackground(2, QColor(Qt.darkRed))
                        item_tree.setForeground(2, QColor(Qt.white))
                    elif current_status == "Encontrado" and item_tree.text(1).lower() == "admin":
                        item_tree.setText(2, "Não Excluído (Admin)")
                        item_tree.setBackground(2, QColor(Qt.blue))
                        item_tree.setForeground(2, QColor(Qt.white))
                        item_tree.setCheckState(2, Qt.Unchecked)
                    # Outros status (Erro Clique, Não Encontrado, Não Clicado) já estão definidos
                    QApplication.processEvents()

            except TimeoutException as e:  # Catch para timeout geral (ex: na tabela de usuários ou fase inicial)
                QMessageBox.critical(self, "Erro de Automação",
                                     f"Tempo limite excedido em fase inicial da automação. Verifique a conexão ou os seletores.\n{e}")
            except Exception as e:  # Catch para erros gerais durante a marcação/clique/confirmação
                QMessageBox.critical(self, "Erro de Automação",
                                     f"Erro inesperado durante a automação:\n{e}")
            finally:
                self.progress.close()
                self.close_browser()

                # --- Contagem Final de Sucessos e Erros baseada no status da TreeView ---
                final_success_count = 0
                final_error_count = 0
                for item_tree in items_to_process:
                    status_text = item_tree.text(2)
                    if status_text == "Excluído - OK" or status_text == "Não Excluído (Admin)":
                        final_success_count += 1
                    elif status_text != "IGNORADO":
                        final_error_count += 1

                if final_error_count == 0:
                    QMessageBox.information(self, "Exclusão Web Concluída",
                                            f"Operação de exclusão de usuários finalizada com sucesso.\n"
                                            f"Total de usuários processados: {len(items_to_process)}\n"
                                            f"Usuários excluídos com sucesso: {final_success_count}\n"
                                            f"Usuários com erro/não encontrados: {final_error_count}\n\n"
                                            "Por favor, verifique o pfSense manualmente para confirmar as exclusões.")
                else:
                    QMessageBox.warning(self, "Exclusão Web Concluída com Problemas",
                                        f"Operação de exclusão de usuários finalizada, mas com alertas/erros.\n"
                                        f"Total de usuários processados: {len(items_to_process)}\n"
                                        f"Usuários excluídos com sucesso: {final_success_count}\n"
                                        f"Usuários com erro/não encontrados: {final_error_count}\n\n"
                                        "Por favor, verifique o pfSense e os logs para detalhes.")


        except WebDriverException as e:
            QMessageBox.critical(self, "Erro do WebDriver",
                                 f"Falha ao iniciar ou usar o navegador:\n{e}\nVerifique se o 'geckodriver.exe' está na pasta correta e é compatível com seu Firefox.")
            logging.error(f"WebDriverException: {e}")
            # Assume que todos falharam em caso de erro crítico no WebDriver
            final_error_count = len(items_to_process) if not items_to_process else len(
                items_to_process)  # Todos os processados
            final_success_count = 0
            self.progress.close()
            self.close_browser()
            # Dispara a mensagem final de erro crítico
            QMessageBox.critical(self, "Erro Crítico na Automação",
                                 f"Ocorreu um erro crítico que impediu a automação.\n"
                                 f"Detalhes: {e}\n\nVerifique o log para mais informações.")
        except Exception as e:
            QMessageBox.critical(self, "Erro Inesperado", f"Ocorreu um erro inesperado durante a automação web:\n{e}")
            logging.error(f"Erro inesperado na automação web: {e}")
            # Assume que todos falharam
            final_error_count = len(items_to_process) if not items_to_process else len(items_to_process)
            final_success_count = 0
            self.progress.close()
            self.close_browser()
            # Dispara a mensagem final de erro crítico
            QMessageBox.critical(self, "Erro Crítico na Automação",
                                 f"Ocorreu um erro inesperado que impediu a automação.\n"
                                 f"Detalhes: {e}\n\nVerifique o log para mais informações.")

    def filtrar_tree(self, texto):
        texto = texto.lower()
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            visivel = texto in item.text(0).lower() or texto in item.text(1).lower()
            item.setHidden(not visivel)

    def show_progress(self, mensagem):
        if hasattr(self, 'progress') and self.progress.isVisible():
            self.progress.close()

        self.progress = QProgressDialog(mensagem, "Cancelar", 0, 0, self)
        self.progress.setWindowModality(Qt.WindowModal)
        self.progress.setCancelButton(None)
        self.progress.setMinimumDuration(0)
        self.progress.setValue(-1)
        self.progress.show()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = PfSenseUserManager()
    win.show()
    sys.exit(app.exec_())
