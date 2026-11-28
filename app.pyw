# Configurador Criado pelo magnânimo, lindo, majestoso: Vitório

import ctypes
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

# --- PALETA DE CORES E ESTILOS DA INTERFACE ---
COLOR_BG = "#0f172a"          # Slate 900 (Fundo principal)
COLOR_CARD = "#1e293b"        # Slate 800 (Fundo dos cartões/frames)
COLOR_ACCENT = "#3b82f6"      # Blue 500 (Cor de destaque / botões principais)
COLOR_ACCENT_HOVER = "#2563eb"# Blue 600 (Cor de hover dos botões principais)
COLOR_TEXT = "#f8fafc"        # Slate 50 (Texto principal claro)
COLOR_TEXT_MUTED = "#94a3b8"  # Slate 400 (Texto secundário / descrições)
COLOR_SUCCESS = "#10b981"     # Emerald 500 (Mensagens de sucesso / [OK])
COLOR_ERROR = "#ef4444"       # Red 500 (Mensagens de erro)
COLOR_BORDER = "#334155"      # Slate 700 (Bordas e separadores)

# --- ROTAS PADRÃO DE SPLIT TUNNELING (editáveis na aba Rotas) ---
DEFAULT_ROUTES = [
    "10.0.0.0/8",
    "172.16.0.0/32",
    "192.168.0.0/16",
    "100.0.0.0/8",
]
ROUTE_VPN_TYPES = ("openvpn", "wireguard", "windows")

# Marcador textual para identificar onde as regras de split tunneling começam nos arquivos
SPLIT_MARKER = "# --- SPLIT TUNNELING E ROTAS ---"


def routes_config_path():
    """Caminho do JSON que guarda as rotas por tipo de VPN."""
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    folder = os.path.join(appdata, "ConfiguradorVPN")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "routes.json")


def normalize_cidr(value):
    """Valida e normaliza um prefixo IPv4 em notação CIDR."""
    text = (value or "").strip()
    if not text or text.startswith("#"):
        return None
    network = ipaddress.IPv4Network(text, strict=False)
    return f"{network.network_address}/{network.prefixlen}"


def parse_routes_text(text):
    """Converte texto (uma rota CIDR por linha) em uma lista validada."""
    routes = []
    seen = set()
    for index, raw in enumerate((text or "").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            cidr = normalize_cidr(line)
        except Exception:
            raise ValueError(f"Rota inválida na linha {index}: {line}")
        if cidr and cidr not in seen:
            seen.add(cidr)
            routes.append(cidr)
    if not routes:
        raise ValueError("Informe pelo menos uma rota IPv4 no formato CIDR (ex.: 10.0.0.0/8).")
    return routes


def cidr_to_ovpn_route(cidr):
    """Converte CIDR (10.0.0.0/8) para a linha route do OpenVPN."""
    network = ipaddress.IPv4Network(cidr, strict=False)
    return f"route {network.network_address} {network.netmask}"


def build_wg_split_block(routes):
    """Bloco injetado em arquivos WireGuard (.conf)."""
    allowed = ", ".join(routes)
    return (
        "# --- SPLIT TUNNELING E ROTAS ---\n"
        "# O WireGuard criará as rotas no seu sistema operacional automaticamente.\n"
        "# Rotas configuradas para direcionar apenas estas faixas pela VPN:\n"
        "\n"
        f"AllowedIPs = {allowed}"
    )


def build_ovpn_split_block(routes):
    """Bloco injetado em arquivos OpenVPN (.ovpn)."""
    route_lines = "\n".join(cidr_to_ovpn_route(cidr) for cidr in routes)
    return (
        "# --- SPLIT TUNNELING E ROTAS ---\n"
        "# Ignora ordem do servidor para redirecionar a internet inteira\n"
        'pull-filter ignore "redirect-gateway"\n'
        "\n"
        "# Novas rotas adicionadas:\n"
        f"{route_lines}"
    )


def ovpn_route_patterns(routes):
    """Padrões de rotas OpenVPN usadas para limpeza/identificação."""
    patterns = set()
    for cidr in list(routes) + list(DEFAULT_ROUTES):
        patterns.add(re.sub(r"\s+", " ", cidr_to_ovpn_route(cidr)).lower())
    return patterns


def default_route_sets():
    return {kind: list(DEFAULT_ROUTES) for kind in ROUTE_VPN_TYPES}


def load_route_sets():
    """Carrega rotas salvas; se o arquivo não existir, usa o padrão para os 3 tipos."""
    path = routes_config_path()
    sets = default_route_sets()
    if not os.path.exists(path):
        return sets
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            return sets
        for kind in ROUTE_VPN_TYPES:
            raw = data.get(kind)
            if isinstance(raw, list):
                parsed = []
                for item in raw:
                    try:
                        cidr = normalize_cidr(str(item))
                    except Exception:
                        continue
                    if cidr:
                        parsed.append(cidr)
                if parsed:
                    sets[kind] = parsed
    except Exception:
        return default_route_sets()
    return sets


def save_route_sets(route_sets):
    path = routes_config_path()
    payload = {kind: list(route_sets.get(kind, DEFAULT_ROUTES)) for kind in ROUTE_VPN_TYPES}
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)

# --- FUNÇÕES UTILITÁRIAS DO SISTEMA ---

def is_admin():
    """Verifica se o script está rodando com privilégios de Administrador no Windows."""
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except Exception:
        return False


def resource_path(relative_path):
    """Retorna o caminho absoluto correto para recursos (como ícones), compatível com PyInstaller."""
    base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_dir, relative_path)

# --- ELEVAÇÃO DE PRIVILÉGIOS (UAC) ---
# Se não for administrador, reinicia o script automaticamente solicitando permissão UAC
if not is_admin():
    ctypes.windll.shell32.ShellExecuteW(
        None, "runas", sys.executable, " ".join(sys.argv), None, 1
    )
    sys.exit()

class VPNConfiguratorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Configurador de VPN")
        self.root.geometry("580x700")
        self.root.configure(bg=COLOR_BG)
        self.root.minsize(560, 640)
        self.root.resizable(True, True)
        self.apply_app_icon()
        self.route_sets = load_route_sets()
        self.route_texts = {}

        # Configurar Estilos Globais do Tkinter (Usando o tema 'clam' como base moderna)
        self.style = ttk.Style()
        self.style.theme_use("clam")
        
        # Customização visual do componente Combobox
        self.style.configure(
            "TCombobox",
            fieldbackground=COLOR_CARD,
            background=COLOR_BORDER,
            bordercolor=COLOR_BORDER,
            arrowcolor=COLOR_CARD,
            font=("Segoe UI", 11)
        )
        self.root.option_add("*TCombobox*Listbox.background", COLOR_CARD)
        self.root.option_add("*TCombobox*Listbox.foreground", COLOR_TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", COLOR_ACCENT)
        self.root.option_add("*TCombobox*Listbox.selectForeground", COLOR_TEXT)

        # Customização das Abas (Notebook)
        self.style.configure("TNotebook", background=COLOR_BG, borderwidth=0)
        self.style.configure(
            "TNotebook.Tab",
            background=COLOR_CARD,
            foreground=COLOR_TEXT_MUTED,
            padding=[14, 8],
            font=("Segoe UI", 10, "bold"),
            borderwidth=0
        )
        self.style.map(
            "TNotebook.Tab",
            background=[("selected", COLOR_ACCENT)],
            foreground=[("selected", COLOR_TEXT)]
        )

        # Variáveis de controle do aplicativo
        self.vpns_dict = {}         # Dicionário contendo as VPNs do Windows encontradas
        self.selected_files = []    # Lista de caminhos dos arquivos .conf / .ovpn carregados
        self.last_save_dir = os.path.expanduser("~") # Diretório padrão para salvar arquivos gerados
        
        self.create_widgets()
        self.refresh_vpns()

    def apply_app_icon(self):
        """Aplica o ícone (.ico ou .png) na janela do aplicativo se disponível."""
        icon_ico = resource_path("icon.ico")
        icon_png = resource_path("icon.png")
        try:
            if os.path.exists(icon_ico):
                self.root.iconbitmap(icon_ico)
        except Exception:
            pass
        try:
            if os.path.exists(icon_png):
                self._app_icon = tk.PhotoImage(file=icon_png)
                self.root.iconphoto(True, self._app_icon)
        except Exception:
            pass

    def create_widgets(self):
        """Constrói a interface gráfica principal com abas e cabeçalho."""
        # Header / Título do App
        header_frame = tk.Frame(self.root, bg=COLOR_BG, pady=15)
        header_frame.pack(fill="x", padx=25)

        title_lbl = tk.Label(
            header_frame,
            text="Configurador de Rotas VPN",
            font=("Segoe UI", 16, "bold"),
            fg=COLOR_TEXT,
            bg=COLOR_BG
        )
        title_lbl.pack(anchor="w")

        subtitle_lbl = tk.Label(
            header_frame,
            text="Configure split tunneling em VPNs do Windows ou em arquivos .conf e .ovpn.",
            font=("Segoe UI", 9),
            fg=COLOR_TEXT_MUTED,
            bg=COLOR_BG
        )
        subtitle_lbl.pack(anchor="w", pady=(2, 0))

        # Divisor visual
        divider = tk.Frame(self.root, height=1, bg=COLOR_BORDER)
        divider.pack(fill="x", padx=25)

        # Sistema de Abas (Notebook)
        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=18, pady=(12, 16))

        tab_windows = tk.Frame(notebook, bg=COLOR_BG)
        tab_files = tk.Frame(notebook, bg=COLOR_BG)
        tab_routes = tk.Frame(notebook, bg=COLOR_BG)
        notebook.add(tab_windows, text="   VPN Windows   ")
        notebook.add(tab_files, text="   Arquivos .conf / .ovpn   ")
        notebook.add(tab_routes, text="   Rotas   ")

        self.create_windows_tab(tab_windows)
        self.create_files_tab(tab_files)
        self.create_routes_tab(tab_routes)

    def create_windows_tab(self, parent):
        """Cria os elementos da aba de gerenciamento de VPNs nativas do Windows."""
        card_frame = tk.Frame(parent, bg=COLOR_CARD, bd=1, relief="flat", highlightbackground=COLOR_BORDER, highlightthickness=1)
        card_frame.pack(fill="x", padx=8, pady=(8, 12))

        inner_card = tk.Frame(card_frame, bg=COLOR_CARD, padx=20, pady=20)
        inner_card.pack(fill="both", expand=True)

        vpn_label = tk.Label(
            inner_card,
            text="VPNs Disponíveis no Windows:",
            font=("Segoe UI", 10, "bold"),
            fg=COLOR_TEXT,
            bg=COLOR_CARD
        )
        vpn_label.pack(anchor="w", pady=(0, 5))

        # Linha contendo o combobox de seleção e o botão de atualizar
        select_frame = tk.Frame(inner_card, bg=COLOR_CARD)
        select_frame.pack(fill="x", pady=5)

        self.vpn_var = tk.StringVar()
        self.vpn_combo = ttk.Combobox(
            select_frame,
            textvariable=self.vpn_var,
            state="readonly",
            height=6
        )
        self.vpn_combo.pack(side="left", fill="x", expand=True, ipady=4)

        self.btn_refresh = tk.Button(
            select_frame,
            text=" ↻ Atualizar ",
            font=("Segoe UI", 10, "bold"),
            bg=COLOR_BORDER,
            fg=COLOR_TEXT,
            activebackground=COLOR_CARD,
            activeforeground=COLOR_TEXT,
            bd=0,
            cursor="hand2",
            padx=10,
            command=self.refresh_vpns
        )
        self.btn_refresh.pack(side="right", padx=(10, 0), ipady=3)

        # Botão principal para aplicar a configuração na VPN selecionada
        self.btn_apply = tk.Button(
            inner_card,
            text="Aplicar Configuração na VPN",
            font=("Segoe UI", 11, "bold"),
            bg=COLOR_ACCENT,
            fg=COLOR_TEXT,
            activebackground=COLOR_ACCENT_HOVER,
            activeforeground=COLOR_TEXT,
            bd=0,
            cursor="hand2",
            pady=10,
            command=self.apply_config
        )
        self.btn_apply.pack(fill="x", pady=(16, 0))

        routes_hint = tk.Label(
            inner_card,
            text="As rotas desta VPN são as da aba Rotas → Windows (independentes do OpenVPN e do WireGuard).",
            font=("Segoe UI", 8),
            fg=COLOR_TEXT_MUTED,
            bg=COLOR_CARD,
            wraplength=480,
            justify="left"
        )
        routes_hint.pack(anchor="w", pady=(8, 0))

        log_label = tk.Label(
            parent,
            text="Status e Operações:",
            font=("Segoe UI", 9, "bold"),
            fg=COLOR_TEXT_MUTED,
            bg=COLOR_BG
        )
        log_label.pack(anchor="w", padx=8, pady=(0, 2))

        # Caixa de texto de log para a aba do Windows
        self.log_text = tk.Text(
            parent,
            height=8,
            bg=COLOR_CARD,
            fg=COLOR_TEXT,
            font=("Consolas", 9),
            bd=1,
            relief="flat",
            highlightbackground=COLOR_BORDER,
            highlightthickness=1,
            padx=10,
            pady=10,
            state="disabled"
        )
        self.log_text.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    def create_files_tab(self, parent):
        """Cria os elementos da aba de manipulação e edição de arquivos .conf e .ovpn."""
        card_frame = tk.Frame(parent, bg=COLOR_CARD, bd=1, relief="flat", highlightbackground=COLOR_BORDER, highlightthickness=1)
        card_frame.pack(fill="x", padx=8, pady=(8, 12))

        inner_card = tk.Frame(card_frame, bg=COLOR_CARD, padx=20, pady=16)
        inner_card.pack(fill="both", expand=True)

        info_lbl = tk.Label(
            inner_card,
            text="Adicione arquivos WireGuard (.conf) ou OpenVPN (.ovpn).\nO app insere as rotas da aba Rotas (cada tipo tem a sua lista). Nos .ovpn, também inclui usuário e senha.",
            font=("Segoe UI", 9),
            fg=COLOR_TEXT_MUTED,
            bg=COLOR_CARD,
            justify="left"
        )
        info_lbl.pack(anchor="w", pady=(0, 10))

        # Botão/Área de clique para carregar arquivos de configuração
        drop_zone = tk.Button(
            inner_card,
            text="Clique para selecionar arquivos .conf ou .ovpn",
            font=("Segoe UI", 10),
            bg=COLOR_BG,
            fg=COLOR_TEXT_MUTED,
            activebackground=COLOR_BORDER,
            activeforeground=COLOR_TEXT,
            bd=0,
            cursor="hand2",
            pady=18,
            command=self.add_config_files
        )
        drop_zone.pack(fill="x")

        list_frame = tk.Frame(inner_card, bg=COLOR_CARD)
        list_frame.pack(fill="x", pady=(12, 0))

        # Lista visual de arquivos carregados
        self.files_listbox = tk.Listbox(
            list_frame,
            height=5,
            bg=COLOR_BG,
            fg=COLOR_TEXT,
            font=("Segoe UI", 9),
            bd=0,
            highlightbackground=COLOR_BORDER,
            highlightthickness=1,
            selectbackground=COLOR_ACCENT,
            selectforeground=COLOR_TEXT,
            activestyle="none"
        )
        self.files_listbox.pack(side="left", fill="x", expand=True)

        btns_col = tk.Frame(list_frame, bg=COLOR_CARD)
        btns_col.pack(side="right", padx=(8, 0), fill="y")

        # Botão para limpar a lista de arquivos carregados
        btn_clear = tk.Button(
            btns_col,
            text="Limpar",
            font=("Segoe UI", 9, "bold"),
            bg=COLOR_BORDER,
            fg=COLOR_TEXT,
            activebackground=COLOR_CARD,
            activeforeground=COLOR_TEXT,
            bd=0,
            cursor="hand2",
            padx=8,
            pady=4,
            command=self.clear_config_files
        )
        btn_clear.pack(fill="x", pady=(6, 0))

        # Container dinâmico para inserção de credenciais (.ovpn)
        self.creds_container = tk.Frame(inner_card, bg=COLOR_CARD)
        
        creds_frame = tk.Frame(self.creds_container, bg=COLOR_CARD)
        creds_frame.pack(fill="x", pady=(12, 0))
        creds_frame.columnconfigure(1, weight=1)
        creds_frame.columnconfigure(3, weight=1)

        user_lbl = tk.Label(
            creds_frame,
            text="Username",
            font=("Segoe UI", 9, "bold"),
            fg=COLOR_TEXT,
            bg=COLOR_CARD
        )
        user_lbl.grid(row=0, column=0, sticky="w", padx=(0, 8))

        self.ovpn_username_var = tk.StringVar()
        user_entry = tk.Entry(
            creds_frame,
            textvariable=self.ovpn_username_var,
            font=("Segoe UI", 10),
            bg=COLOR_BG,
            fg=COLOR_TEXT,
            insertbackground=COLOR_TEXT,
            relief="flat",
            highlightbackground=COLOR_BORDER,
            highlightthickness=1,
            highlightcolor=COLOR_ACCENT
        )
        user_entry.grid(row=0, column=1, sticky="ew")

        pass_lbl = tk.Label(
            creds_frame,
            text="Password",
            font=("Segoe UI", 9, "bold"),
            fg=COLOR_TEXT,
            bg=COLOR_CARD
        )
        pass_lbl.grid(row=0, column=2, sticky="w", padx=(12, 8))

        self.ovpn_password_var = tk.StringVar()
        pass_entry = tk.Entry(
            creds_frame,
            textvariable=self.ovpn_password_var,
            font=("Segoe UI", 10),
            bg=COLOR_BG,
            fg=COLOR_TEXT,
            insertbackground=COLOR_TEXT,
            relief="flat",
            highlightbackground=COLOR_BORDER,
            highlightthickness=1,
            highlightcolor=COLOR_ACCENT,
            show="*"
        )
        pass_entry.grid(row=0, column=3, sticky="ew")

        creds_hint = tk.Label(
            self.creds_container,
            text="Usado apenas em arquivos .ovpn (bloco auth-user-pass).",
            font=("Segoe UI", 8),
            fg=COLOR_TEXT_MUTED,
            bg=COLOR_CARD,
            justify="left"
        )
        creds_hint.pack(anchor="w", pady=(6, 0))

        # Botão para processar os arquivos selecionados
        self.btn_process_files = tk.Button(
            inner_card,
            text="Processar e Gerar Arquivos",
            font=("Segoe UI", 11, "bold"),
            bg=COLOR_ACCENT,
            fg=COLOR_TEXT,
            activebackground=COLOR_ACCENT_HOVER,
            activeforeground=COLOR_TEXT,
            bd=0,
            cursor="hand2",
            pady=10,
            command=self.process_config_files
        )
        self.btn_process_files.pack(fill="x", pady=(16, 0))

        # Botão para injetar arquivos diretamente nos aplicativos
        self.btn_inject_files = tk.Button(
            inner_card,
            text="Injetar Arquivos nos Apps (OpenVPN/WireGuard)",
            font=("Segoe UI", 11, "bold"),
            bg=COLOR_SUCCESS,
            fg=COLOR_TEXT,
            activebackground="#059669",
            activeforeground=COLOR_TEXT,
            bd=0,
            cursor="hand2",
            pady=10,
            command=self.inject_config_files
        )
        self.btn_inject_files.pack(fill="x", pady=(8, 0))

        log_label = tk.Label(
            parent,
            text="Status dos arquivos:",
            font=("Segoe UI", 9, "bold"),
            fg=COLOR_TEXT_MUTED,
            bg=COLOR_BG
        )
        log_label.pack(anchor="w", padx=8, pady=(0, 2))

        # Caixa de texto de log para a aba de arquivos
        self.files_log_text = tk.Text(
            parent,
            height=7,
            bg=COLOR_CARD,
            fg=COLOR_TEXT,
            font=("Consolas", 9),
            bd=1,
            relief="flat",
            highlightbackground=COLOR_BORDER,
            highlightthickness=1,
            padx=10,
            pady=10,
            state="disabled"
        )
        self.files_log_text.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    def create_routes_tab(self, parent):
        """Aba para editar as rotas de split tunneling de cada tipo de VPN."""
        info_lbl = tk.Label(
            parent,
            text="Uma rota CIDR por linha. Cada tipo de VPN usa a própria lista — o Windows pode ser diferente do OpenVPN e do WireGuard.",
            font=("Segoe UI", 9),
            fg=COLOR_TEXT_MUTED,
            bg=COLOR_BG,
            wraplength=520,
            justify="left"
        )
        info_lbl.pack(anchor="w", padx=8, pady=(8, 6))

        sections = [
            ("openvpn", "OpenVPN (.ovpn)"),
            ("wireguard", "WireGuard (.conf)"),
            ("windows", "Windows (VPN nativa)"),
        ]
        for kind, title in sections:
            card = tk.Frame(
                parent,
                bg=COLOR_CARD,
                bd=1,
                relief="flat",
                highlightbackground=COLOR_BORDER,
                highlightthickness=1
            )
            card.pack(fill="both", expand=True, padx=8, pady=(0, 8))

            header = tk.Label(
                card,
                text=title,
                font=("Segoe UI", 10, "bold"),
                fg=COLOR_TEXT,
                bg=COLOR_CARD
            )
            header.pack(anchor="w", padx=12, pady=(8, 4))

            text = tk.Text(
                card,
                height=4,
                bg=COLOR_BG,
                fg=COLOR_TEXT,
                font=("Consolas", 9),
                bd=0,
                relief="flat",
                highlightbackground=COLOR_BORDER,
                highlightthickness=1,
                insertbackground=COLOR_TEXT,
                padx=8,
                pady=6
            )
            text.pack(fill="both", expand=True, padx=12, pady=(0, 10))
            text.insert("1.0", "\n".join(self.route_sets.get(kind, DEFAULT_ROUTES)))
            self.route_texts[kind] = text

        btns = tk.Frame(parent, bg=COLOR_BG)
        btns.pack(fill="x", padx=8, pady=(0, 10))

        btn_save = tk.Button(
            btns,
            text="Salvar rotas",
            font=("Segoe UI", 10, "bold"),
            bg=COLOR_ACCENT,
            fg=COLOR_TEXT,
            activebackground=COLOR_ACCENT_HOVER,
            activeforeground=COLOR_TEXT,
            bd=0,
            cursor="hand2",
            padx=12,
            pady=8,
            command=self.save_routes_from_ui
        )
        btn_save.pack(side="left", fill="x", expand=True)

        btn_reset = tk.Button(
            btns,
            text="Restaurar padrão",
            font=("Segoe UI", 10, "bold"),
            bg=COLOR_BORDER,
            fg=COLOR_TEXT,
            activebackground=COLOR_CARD,
            activeforeground=COLOR_TEXT,
            bd=0,
            cursor="hand2",
            padx=12,
            pady=8,
            command=self.restore_default_routes
        )
        btn_reset.pack(side="left", fill="x", expand=True, padx=(8, 0))

    def routes_from_editor(self, kind):
        """Lê e valida as rotas do editor correspondente."""
        widget = self.route_texts.get(kind)
        if widget is None:
            return list(self.route_sets.get(kind, DEFAULT_ROUTES))
        return parse_routes_text(widget.get("1.0", tk.END))

    def collect_route_sets_from_ui(self):
        collected = {}
        for kind in ROUTE_VPN_TYPES:
            collected[kind] = self.routes_from_editor(kind)
        return collected

    def save_routes_from_ui(self):
        """Valida, persiste e aplica as rotas digitadas na aba."""
        try:
            self.route_sets = self.collect_route_sets_from_ui()
            save_route_sets(self.route_sets)
        except ValueError as exc:
            messagebox.showerror("Rotas inválidas", str(exc))
            return
        except Exception as exc:
            messagebox.showerror("Erro", f"Não foi possível salvar as rotas:\n{exc}")
            return
        messagebox.showinfo("Rotas", "Rotas salvas. Cada tipo de VPN usará a lista correspondente.")

    def restore_default_routes(self):
        """Volta as três listas para as rotas padrão do aplicativo."""
        if not messagebox.askyesno("Restaurar padrão", "Substituir as rotas dos 3 tipos pelas faixas padrão?"):
            return
        self.route_sets = default_route_sets()
        for kind in ROUTE_VPN_TYPES:
            widget = self.route_texts.get(kind)
            if widget is None:
                continue
            widget.delete("1.0", tk.END)
            widget.insert("1.0", "\n".join(self.route_sets[kind]))
        try:
            save_route_sets(self.route_sets)
        except Exception as exc:
            messagebox.showerror("Erro", f"Não foi possível salvar as rotas padrão:\n{exc}")
            return
        messagebox.showinfo("Rotas", "Rotas padrão restauradas para OpenVPN, WireGuard e Windows.")

    def validate_needed_routes(self, kinds):
        """Valida as listas de rotas necessárias antes de aplicar/gerar arquivos."""
        try:
            for kind in kinds:
                self.routes_from_editor(kind)
        except ValueError as exc:
            messagebox.showerror("Rotas inválidas", str(exc))
            return False
        return True

    def update_creds_visibility(self):
        """Exibe ou oculta o container de credenciais OpenVPN dependendo se há arquivos .ovpn na lista."""
        has_ovpn = any(os.path.splitext(path)[1].lower() == ".ovpn" for path in self.selected_files)
        if has_ovpn:
            self.creds_container.pack(fill="x", pady=(12, 0), before=self.btn_process_files)
        else:
            self.creds_container.pack_forget()

    def log(self, message, level="info"):
        """Escreve uma mensagem de log na aba do Windows."""
        self._write_log(self.log_text, message, level)

    def files_log(self, message, level="info"):
        """Escreve uma mensagem de log na aba de arquivos."""
        self._write_log(self.files_log_text, message, level)

    def _write_log(self, widget, message, level="info"):
        """Método helper interno para formatar e injetar logs coloridos/prefixados nas Textboxes."""
        widget.configure(state="normal")
        if level == "success":
            prefix = "[OK] "
        elif level == "error":
            prefix = "[ERRO] "
        else:
            prefix = "[INFO] "

        widget.insert(tk.END, prefix + message + "\n")
        widget.see(tk.END)
        widget.configure(state="disabled")

    def add_config_files(self):
        """Abre o diálogo de arquivos para selecionar um ou mais arquivos .conf ou .ovpn."""
        paths = filedialog.askopenfilenames(
            title="Selecione arquivos .conf ou .ovpn",
            filetypes=[
                ("Arquivos de VPN", "*.conf *.ovpn"),
                ("WireGuard (.conf)", "*.conf"),
                ("OpenVPN (.ovpn)", "*.ovpn"),
                ("Todos os arquivos", "*.*"),
            ]
        )
        added = 0
        for path in paths:
            ext = os.path.splitext(path)[1].lower()
            if ext not in (".conf", ".ovpn"):
                self.files_log(f"Ignorado (extensão inválida): {os.path.basename(path)}", "error")
                continue
            if path not in self.selected_files:
                self.selected_files.append(path)
                added += 1
        self.refresh_files_listbox()
        self.update_creds_visibility()
        if added:
            self.files_log(f"{added} arquivo(s) adicionado(s).", "success")

    def clear_config_files(self):
        """Limpa todos os arquivos carregados da lista e limpa o log correspondente."""
        self.selected_files = []
        self.refresh_files_listbox()
        self.update_creds_visibility()
        self.files_log_text.configure(state="normal")
        self.files_log_text.delete("1.0", tk.END)
        self.files_log_text.configure(state="disabled")

    def refresh_files_listbox(self):
        """Atualiza visualmente a Listbox com os nomes dos arquivos selecionados."""
        self.files_listbox.delete(0, tk.END)
        for path in self.selected_files:
            self.files_listbox.insert(tk.END, os.path.basename(path))

    def read_text_file(self, filepath):
        """Lê um arquivo de texto testando múltiplos encodings para evitar erros de caractere (UnicodeDecodeError)."""
        last_error = None
        for encoding in ("utf-8-sig", "utf-8", "utf-16", "cp1252"):
            try:
                with open(filepath, "r", encoding=encoding) as f:
                    return f.read()
            except Exception as e:
                last_error = e
        raise last_error or OSError("Não foi possível ler o arquivo.")

    def process_conf_content(self, content):
        """Processa o conteúdo de um arquivo WireGuard (.conf) injetando as regras de split tunneling."""
        lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        cleaned = []
        i = 0
        # Remove blocos de split tunneling anteriores para evitar duplicações
        while i < len(lines):
            stripped = lines[i].strip()
            if stripped == SPLIT_MARKER:
                i += 1
                while i < len(lines):
                    current = lines[i].strip()
                    if current == "" or current.startswith("#") or current.lower().startswith("allowedips"):
                        i += 1
                        if current.lower().startswith("allowedips"):
                            break
                        continue
                    break
                continue
            if stripped.lower().startswith("allowedips"):
                i += 1
                continue
            cleaned.append(lines[i])
            i += 1

        result = []
        inserted = False
        # Insere o bloco de rotas logo após a seção [Peer]
        for line in cleaned:
            result.append(line)
            if not inserted and line.strip().lower() == "[peer]":
                result.append(build_wg_split_block(self.routes_from_editor("wireguard")))
                inserted = True

        if not inserted:
            if result and result[-1].strip() != "":
                result.append("")
            result.append(build_wg_split_block(self.routes_from_editor("wireguard")))

        text = "\n".join(result)
        if not text.endswith("\n"):
            text += "\n"
        return text

    def ovpn_auth_block(self, username, password):
        """Gera o bloco formatado de autenticação automática de usuário e senha para OpenVPN."""
        return (
            "<auth-user-pass>\n"
            f"{username}\n"
            f"{password}\n"
            "</auth-user-pass>"
        )

    def process_ovpn_content(self, content, username="", password=""):
        """Processa o conteúdo de um arquivo OpenVPN (.ovpn), limpando rotas antigas e injetando novas regras e credenciais."""
        ovpn_routes = self.routes_from_editor("openvpn")
        ovpn_patterns = ovpn_route_patterns(ovpn_routes)
        lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        cleaned = []
        i = 0
        while i < len(lines):
            stripped = lines[i].strip()
            # Remove blocos de autenticação anteriores
            if stripped.lower() == "<auth-user-pass>":
                i += 1
                while i < len(lines) and lines[i].strip().lower() != "</auth-user-pass>":
                    i += 1
                if i < len(lines):
                    i += 1
                continue
            # Remove blocos de split tunneling antigos
            if stripped == SPLIT_MARKER:
                i += 1
                while i < len(lines):
                    current = lines[i].strip()
                    current_norm = re.sub(r"\s+", " ", current).lower()
                    if (
                        current == ""
                        or current.startswith("#")
                        or current_norm.startswith("pull-filter ignore")
                        or current_norm.startswith("route ")
                        or current_norm in ovpn_patterns
                    ):
                        i += 1
                        continue
                    break
                continue

            normalized = re.sub(r"\s+", " ", stripped).lower()
            if normalized == "auth-user-pass" or normalized.startswith("auth-user-pass "):
                i += 1
                continue
            if normalized.startswith('pull-filter ignore "redirect-gateway"') or normalized in ovpn_patterns:
                i += 1
                continue
            if normalized.startswith("redirect-gateway"):
                cleaned.append("# " + lines[i].lstrip())
                i += 1
                continue
            cleaned.append(lines[i])
            i += 1

        while cleaned and cleaned[-1].strip() == "":
            cleaned.pop()
        cleaned.append("")
        cleaned.append(build_ovpn_split_block(ovpn_routes))
        if username or password:
            cleaned.append("")
            cleaned.append(self.ovpn_auth_block(username, password))

        text = "\n".join(cleaned)
        if not text.endswith("\n"):
            text += "\n"
        return text

    def output_path_for(self, filepath, folder):
        """Gera um nome de arquivo de saída único (adicionando sufixos _split se necessário) para evitar sobrescrever originais."""
        filename = os.path.basename(filepath)
        name, ext = os.path.splitext(filename)
        candidate = os.path.join(folder, f"{name}_split{ext}")
        counter = 2
        while os.path.exists(candidate):
            candidate = os.path.join(folder, f"{name}_split_{counter}{ext}")
            counter += 1
        return candidate

    def choose_output_folder(self):
        """Abre o diálogo de escolha de pasta de destino."""
        folder = filedialog.askdirectory(
            title="Escolha a pasta para salvar os arquivos configurados",
            initialdir=self.last_save_dir,
            mustexist=True,
        )
        if folder:
            self.last_save_dir = folder
        return folder

    def inject_openvpn(self, filepath):
        """Injeta um arquivo .ovpn no OpenVPN Connect usando o método de importação oficial."""
        openvpn_path = r"C:\Program Files\OpenVPN Connect\OpenVPNConnect.exe"
        if not os.path.exists(openvpn_path):
            # Tenta também o caminho alternativo (x86)
            openvpn_path = r"C:\Program Files (x86)\OpenVPN Connect\OpenVPNConnect.exe"
            if not os.path.exists(openvpn_path):
                raise FileNotFoundError("OpenVPN Connect não encontrado. Verifique se está instalado.")
        
        # Usa o operador & para invocar o executável diretamente e capturar a saída JSON
        cmd = f'& "{openvpn_path}" --import-profile="{filepath}" --accept-gdpr --skip-startup-dialogs'
        code, stdout, stderr = self.run_powershell(cmd)
        
        if code != 0:
            raise Exception(f"Erro ao injetar no OpenVPN Connect: {stderr}")
        return True

    def inject_wireguard(self, filepath, original_filename):
        """Injeta um arquivo .conf no WireGuard copiando para a pasta de configurações e registrando o serviço."""
        wireguard_exe = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "WireGuard", "wireguard.exe")
        wg_config_dir = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "WireGuard", "Data", "Configurations")
        
        if not os.path.exists(wireguard_exe):
            raise FileNotFoundError("WireGuard não encontrado em C:\\Program Files\\WireGuard\\")
        
        # Garante que a pasta de configurações existe
        if not os.path.exists(wg_config_dir):
            os.makedirs(wg_config_dir, exist_ok=True)
        
        # Usa o nome original do arquivo (sem _split ou sufixos)
        filename = original_filename
        dest_path = os.path.join(wg_config_dir, filename)
        
        # Remove serviço anterior se existir
        tunnel_name = os.path.splitext(filename)[0]
        uninstall_cmd = f'& "{wireguard_exe}" /uninstalltunnelservice {tunnel_name} 2>$null'
        self.run_powershell(uninstall_cmd)
        
        # Copia o arquivo para a pasta de configurações
        shutil.copy2(filepath, dest_path)
        
        # Instala o serviço do túnel
        install_cmd = f'& "{wireguard_exe}" /installtunnelservice "{dest_path}"'
        code, stdout, stderr = self.run_powershell(install_cmd)
        
        if code != 0:
            raise Exception(f"Erro ao registrar túnel no WireGuard: {stderr}")
        return True

    def process_config_files(self):
        """Executa o processamento em lote de todos os arquivos de configuração carregados."""
        if not self.selected_files:
            messagebox.showwarning("Aviso", "Selecione pelo menos um arquivo .conf ou .ovpn.")
            return

        self.btn_process_files.configure(state="disabled", text="Processando...")
        self.root.update()

        username = self.ovpn_username_var.get().strip()
        password = self.ovpn_password_var.get()
        has_ovpn = any(os.path.splitext(path)[1].lower() == ".ovpn" for path in self.selected_files)
        
        # Validação de credenciais caso haja arquivos .ovpn na lista
        if has_ovpn and (not username or not password.strip()):
            messagebox.showwarning(
                "Aviso",
                "Preencha Username e Password para incluir as credenciais nos arquivos .ovpn."
            )
            self.btn_process_files.configure(state="normal", text="Processar e Gerar Arquivos")
            return

        needed = set()
        for path in self.selected_files:
            ext = os.path.splitext(path)[1].lower()
            if ext == ".conf":
                needed.add("wireguard")
            elif ext == ".ovpn":
                needed.add("openvpn")
        if not self.validate_needed_routes(needed):
            self.btn_process_files.configure(state="normal", text="Processar e Gerar Arquivos")
            return

        pending = []
        errors = 0
        for filepath in list(self.selected_files):
            filename = os.path.basename(filepath)
            ext = os.path.splitext(filepath)[1].lower()
            self.files_log(f"Processando '{filename}'...")
            try:
                original = self.read_text_file(filepath)
                if ext == ".conf":
                    updated = self.process_conf_content(original)
                elif ext == ".ovpn":
                    updated = self.process_ovpn_content(original, username, password)
                    self.files_log(f"Credenciais incluídas em '{filename}'.", "success")
                else:
                    self.files_log(f"Extensão não suportada: {filename}", "error")
                    errors += 1
                    continue
                pending.append((filepath, updated))
                self.files_log(f"Configuração pronta: {filename}", "success")
            except Exception as e:
                errors += 1
                self.files_log(f"Falha em '{filename}': {e}", "error")

        if not pending:
            self.btn_process_files.configure(state="normal", text="Processar e Gerar Arquivos")
            messagebox.showerror("Erro", "Nenhum arquivo pôde ser configurado. Veja o status.")
            return

        dest_folder = self.choose_output_folder()
        if not dest_folder:
            self.btn_process_files.configure(state="normal", text="Processar e Gerar Arquivos")
            self.files_log("Salvamento cancelado. Nenhum arquivo foi gravado.", "info")
            return

        generated = []
        for filepath, updated in pending:
            filename = os.path.basename(filepath)
            try:
                dest = self.output_path_for(filepath, dest_folder)
                with open(dest, "w", encoding="utf-8", newline="\n") as f:
                    f.write(updated)
                generated.append(dest)
                self.files_log(f"Arquivo salvo: {dest}", "success")
            except Exception as e:
                errors += 1
                self.files_log(f"Falha ao salvar '{filename}': {e}", "error")

        self.btn_process_files.configure(state="normal", text="Processar e Gerar Arquivos")

        if generated and not errors:
            self.files_log("Processo concluído!", "success")
            names = "\n".join(os.path.basename(p) for p in generated)
            messagebox.showinfo(
                "Sucesso",
                f"Arquivo(s) salvo(s) em:\n{dest_folder}\n\n{names}",
            )
        elif generated:
            messagebox.showwarning(
                "Concluído com avisos",
                f"{len(generated)} arquivo(s) salvo(s) em:\n{dest_folder}\n\n{errors} erro(s). Veja o status."
            )
        else:
            messagebox.showerror("Erro", "Nenhum arquivo pôde ser salvo. Veja o status.")

    def inject_config_files(self):
        """Processa e injeta os arquivos diretamente nos aplicativos OpenVPN Connect e WireGuard."""
        if not self.selected_files:
            messagebox.showwarning("Aviso", "Selecione pelo menos um arquivo .conf ou .ovpn.")
            return

        self.btn_inject_files.configure(state="disabled", text="Injetando...")
        self.root.update()

        username = self.ovpn_username_var.get().strip()
        password = self.ovpn_password_var.get()
        has_ovpn = any(os.path.splitext(path)[1].lower() == ".ovpn" for path in self.selected_files)
        
        # Validação de credenciais caso haja arquivos .ovpn na lista
        if has_ovpn and (not username or not password.strip()):
            messagebox.showwarning(
                "Aviso",
                "Preencha Username e Password para incluir as credenciais nos arquivos .ovpn."
            )
            self.btn_inject_files.configure(state="normal", text="Injetar Arquivos nos Apps (OpenVPN/WireGuard)")
            return

        needed = set()
        for path in self.selected_files:
            ext = os.path.splitext(path)[1].lower()
            if ext == ".conf":
                needed.add("wireguard")
            elif ext == ".ovpn":
                needed.add("openvpn")
        if not self.validate_needed_routes(needed):
            self.btn_inject_files.configure(state="normal", text="Injetar Arquivos nos Apps (OpenVPN/WireGuard)")
            return

        errors = 0
        injected = 0

        for filepath in list(self.selected_files):
            filename = os.path.basename(filepath)
            ext = os.path.splitext(filepath)[1].lower()
            self.files_log(f"Processando '{filename}' para injeção...")
            
            try:
                original = self.read_text_file(filepath)
                if ext == ".conf":
                    updated = self.process_conf_content(original)
                elif ext == ".ovpn":
                    updated = self.process_ovpn_content(original, username, password)
                    self.files_log(f"Credenciais incluídas em '{filename}'.", "success")
                else:
                    self.files_log(f"Extensão não suportada: {filename}", "error")
                    errors += 1
                    continue
                
                # Cria arquivo temporário com o nome original do arquivo para WireGuard
                # Isso garante que o túnel tenha o nome correto
                temp_dir = tempfile.gettempdir()
                temp_path = os.path.join(temp_dir, filename)
                
                # Se já existe, remove
                if os.path.exists(temp_path):
                    try:
                        os.unlink(temp_path)
                    except:
                        pass
                
                with open(temp_path, 'w', encoding='utf-8', newline='\n') as f:
                    f.write(updated)
                
                self.files_log(f"Arquivo temporário criado: {temp_path}", "info")
                
                # Injeta no aplicativo apropriado
                if ext == ".ovpn":
                    self.files_log(f"Injetando '{filename}' no OpenVPN Connect...")
                    self.inject_openvpn(temp_path)
                    self.files_log(f"'{filename}' injetado com sucesso no OpenVPN Connect!", "success")
                    injected += 1
                elif ext == ".conf":
                    self.files_log(f"Injetando '{filename}' no WireGuard...")
                    self.inject_wireguard(temp_path, filename)
                    self.files_log(f"'{filename}' injetado com sucesso no WireGuard!", "success")
                    injected += 1
                
                # Remove arquivo temporário
                try:
                    os.unlink(temp_path)
                except:
                    pass
                    
            except FileNotFoundError as e:
                errors += 1
                self.files_log(f"Erro em '{filename}': {e}", "error")
            except Exception as e:
                errors += 1
                self.files_log(f"Falha ao injetar '{filename}': {e}", "error")

        self.btn_inject_files.configure(state="normal", text="Injetar Arquivos nos Apps (OpenVPN/WireGuard)")

        if injected and not errors:
            self.files_log("Injeção concluída com sucesso!", "success")
            messagebox.showinfo("Sucesso", f"{injected} arquivo(s) injetado(s) no(s) aplicativo(s)!")
        elif injected:
            messagebox.showwarning(
                "Concluído com avisos",
                f"{injected} arquivo(s) injetado(s) com sucesso.\n{errors} erro(s). Veja o status."
            )
        else:
            messagebox.showerror("Erro", "Nenhum arquivo pôde ser injetado. Veja o status.")

    def run_powershell(self, cmd):
        """Executa um comando no PowerShell do Windows de forma oculta e captura o resultado."""
        try:
            result = subprocess.run(
                ["powershell", "-Command", cmd],
                capture_output=True,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            return result.returncode, result.stdout, result.stderr
        except Exception as e:
            return -1, "", str(e)

    def get_vpn_connections(self):
        """Varre os arquivos de phonebook (.pbk) e comandos do PowerShell para descobrir conexões VPN cadastradas no Windows."""
        vpns = {} # name -> is_all_user (bool)
        
        def parse_pbk(filepath):
            names = []
            if not os.path.exists(filepath):
                return names
            try:
                content = ""
                for encoding in ["utf-8", "utf-16", "cp1252"]:
                    try:
                        with open(filepath, "r", encoding=encoding) as f:
                            content = f.read()
                        break
                    except Exception:
                        continue
                if not content:
                    return names
                
                for line in content.splitlines():
                    line = line.strip()
                    if line.startswith("[") and line.endswith("]"):
                        name = line[1:-1].strip()
                        if name:
                            names.append(name)
            except Exception as e:
                self.log(f"Erro ao ler phonebook '{filepath}': {e}", "info")
            return names

        # 1. Verifica no phonebook global (ProgramData)
        programdata = os.environ.get("ProgramData", r"C:\ProgramData")
        system_pbk = os.path.join(programdata, r"Microsoft\Network\Connections\Pbk\rasphone.pbk")
        for name in parse_pbk(system_pbk):
            vpns[name] = True
            
        # 2. Verifica no phonebook do usuário atual (AppData)
        appdata = os.environ.get("APPDATA")
        if appdata:
            user_pbk = os.path.join(appdata, r"Microsoft\Network\Connections\Pbk\rasphone.pbk")
            for name in parse_pbk(user_pbk):
                if name not in vpns:
                    vpns[name] = False
                    
        # 3. Varre pastas de outros usuários em C:\Users
        users_dir = r"C:\Users"
        if os.path.exists(users_dir):
            try:
                for username in os.listdir(users_dir):
                    user_path = os.path.join(users_dir, username)
                    if os.path.isdir(user_path) and username.lower() not in ["public", "default", "default user", "all users"]:
                        pbk_path = os.path.join(user_path, r"AppData\Roaming\Microsoft\Network\Connections\Pbk\rasphone.pbk")
                        for name in parse_pbk(pbk_path):
                            if name not in vpns:
                                vpns[name] = False
            except Exception:
                pass
                
        # 4. Fallback via PowerShell caso nenhum .pbk tenha retornado conexões
        if not vpns:
            code, stdout, stderr = self.run_powershell("Get-VpnConnection | Select-Object -ExpandProperty Name")
            if code == 0:
                for name in stdout.splitlines():
                    name = name.strip()
                    if name:
                        vpns[name] = False
            code, stdout, stderr = self.run_powershell("Get-VpnConnection -AllUserConnection | Select-Object -ExpandProperty Name")
            if code == 0:
                for name in stdout.splitlines():
                    name = name.strip()
                    if name:
                        vpns[name] = True

        return vpns

    def refresh_vpns(self):
        """Atualiza a lista de VPNs nativas do Windows exibidas no Combobox."""
        self.vpn_combo.set("")
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", tk.END)
        self.log_text.configure(state="disabled")
        
        self.log("Buscando VPNs cadastradas no Windows (arquivos .pbk)...")
        
        self.vpns_dict = self.get_vpn_connections()
        vpns = list(self.vpns_dict.keys())
        
        if vpns:
            self.vpn_combo["values"] = vpns
            self.vpn_combo.set(vpns[0])
            self.log(f"Encontrada(s) {len(vpns)} VPN(s): {', '.join(vpns)}", "success")
        else:
            self.vpn_combo["values"] = []
            self.log("Nenhuma VPN cadastrada no Windows foi encontrada.", "error")

    def apply_config(self):
        """Aplica as configurações de Split Tunneling e rotas na VPN nativa selecionada do Windows."""
        vpn_name = self.vpn_var.get()
        if not vpn_name:
            messagebox.showwarning("Aviso", "Selecione uma VPN válida primeiro.")
            return

        if not self.validate_needed_routes(["windows"]):
            return

        windows_routes = self.routes_from_editor("windows")
        self.btn_apply.configure(state="disabled", text="Configurando...")
        self.root.update()

        self.log(f"Iniciando configuração para: '{vpn_name}'")
        
        is_all_user = self.vpns_dict.get(vpn_name, False)
        
        def run_vpn_cmd(cmd_template):
            """Função auxiliar para executar comandos de VPN lidando com o parâmetro de escopo (AllUserConnection)."""
            all_user_flag = " -AllUserConnection" if is_all_user else ""
            cmd = cmd_template.replace("{flag}", all_user_flag)
            code, stdout, stderr = self.run_powershell(cmd)
            
            if code != 0:
                alt_flag = "" if is_all_user else " -AllUserConnection"
                alt_cmd = cmd_template.replace("{flag}", alt_flag)
                code_alt, stdout_alt, stderr_alt = self.run_powershell(alt_cmd)
                if code_alt == 0:
                    return 0, stdout_alt, stderr_alt
            return code, stdout, stderr

        # 1. Ativa o Split Tunneling (desabilitando o gateway padrão remoto)
        self.log("Configurando Split Tunneling (desativando Gateway Padrão)...")
        cmd_split_template = f"Set-VpnConnection -Name '{vpn_name}' -SplitTunneling $true{{flag}}"
        code, stdout, stderr = run_vpn_cmd(cmd_split_template)
        
        if code == 0:
            self.log("Split Tunneling ativado com sucesso.", "success")
        else:
            self.log(f"Erro ao configurar Split Tunneling: {stderr.strip()}", "error")

        # 2. Adiciona as rotas específicas para direcionar pela VPN (lista da aba Rotas → Windows)
        for route in windows_routes:
            prefix = route
            self.log(f"Adicionando rota {route}...")
            cmd_route_template = f"Add-VpnConnectionRoute -ConnectionName '{vpn_name}' -DestinationPrefix '{prefix}'{{flag}} -PassThru -ErrorAction SilentlyContinue"
            code, stdout, stderr = run_vpn_cmd(cmd_route_template)
            
            if code == 0:
                self.log(f"Rota {route} configurada com sucesso.", "success")
            else:
                self.log(f"Nota/Erro na rota {route}: {stderr.strip() or 'Talvez a rota já exista.'}", "info")

        self.log("Processo concluído!", "success")
        self.btn_apply.configure(state="normal", text="Aplicar Configuração na VPN")
        messagebox.showinfo("Sucesso", f"Configuração aplicada para a VPN '{vpn_name}'!")

if __name__ == "__main__":
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ConfiguradorVPN.App")
    except Exception:
        pass
    root = tk.Tk()
    app = VPNConfiguratorApp(root)
    root.mainloop()