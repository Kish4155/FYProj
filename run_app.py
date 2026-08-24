import subprocess
import webbrowser
import time
import os
import sys
import threading

def main():
    print("\n" + "="*70)
    print("  [CAMPUS-EYE] AI Surveillance & Face Recognition Hub")
    print("  Launching local Flask application on http://127.0.0.1:5050...")
    print("="*70 + "\n")

    app_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py")
    
    def open_browser():
        time.sleep(1.8)
        print("[Launcher] Opening default web browser to http://127.0.0.1:5050 ...")
        webbrowser.open("http://127.0.0.1:5050")

    threading.Thread(target=open_browser, daemon=True).start()

    # Use subprocess.run with argument list for clean Windows execution
    try:
        subprocess.run([sys.executable, app_path], check=True)
    except KeyboardInterrupt:
        print("\n[Launcher] Shutting down CAMPUS-EYE server.")

if __name__ == "__main__":
    main()
