import subprocess
import sys

def run():
    print("Verificando dependências...")
    try:
        import PyInstaller
        print("PyInstaller já está instalado.")
    except ImportError:
        print("PyInstaller não encontrado. Instalando via pip...")
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])
            print("PyInstaller instalado com sucesso.")
        except Exception as e:
            print(f"Erro ao instalar PyInstaller: {e}")
            sys.exit(1)
    
    print("Compilando o aplicativo...")
    # Executar pyinstaller
    cmd = [
        "pyinstaller",
        "--onefile",
        "--windowed", # Equivalente a --noconsole
        "--name", "ConfiguradorVPN",
        "--icon", "icon.ico",
        "--add-data", "icon.ico;.",
        "--add-data", "icon.png;.",
        "app.pyw"
    ]
    try:
        subprocess.check_call(cmd)
        print("\nProcesso concluído com sucesso! O executável final está na pasta 'dist'.")
    except Exception as e:
        print(f"Erro durante a compilação: {e}")
        sys.exit(1)

if __name__ == "__main__":
    run()
