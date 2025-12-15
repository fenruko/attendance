import subprocess
import sys
import os

def install_requirements():
    print("Installing required packages...")
    
    packages = [
        # Core Framework & Server
        "flask",
        "flask-cors",
        "requests",
        "schedule",
        
        # Data & Excel
        "pandas",
        "numpy",
        "openpyxl",
        "xlsxwriter",
        
        # GUI & Interface
        "tkcalendar",
        "pystray",
        "keyboard",          # For global background scanning
        
        # Image Processing & OCR
        "pillow",
        "pytesseract",       # For Product Scanner OCR
        "langdetect",        # For detecting language in OCR text
        "python-barcode",    # For generating barcodes (module is 'barcode')
        
        # Text & Formatting
        "python-dateutil",
        "arabic-reshaper",   # For correct Arabic text display
        "python-bidi",       # For correct Arabic text display
        
        # System & Automation
        "pywin32",           # For clipboard and system integration on Windows
        "matplotlib",        # For Dashboard charts
        
        # Web Automation (For WhatsApp Bot)
        "selenium",
        "webdriver-manager",
	"sentence-transformers",
	"win10toast",
	"plyer"
    ]
    
    for package in packages:
        print(f"Installing {package}...")
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", package])
        except subprocess.CalledProcessError:
            print(f"FAILED to install {package}. Please check your internet connection or try manually.")

    print("\nAll Python packages installed successfully!")
    
    # Check for Tesseract Binary (Guidance for user)
    print("\n------------------------------------------------")
    print("⚠️  IMPORTANT OCR REQUIREMENT ⚠️")
    print("For the Product Scanner to work, you must install Tesseract-OCR software on your computer.")
    print("1. Download it here: https://github.com/UB-Mannheim/tesseract/wiki")
    print("2. Install it (Standard path: C:\\Program Files\\Tesseract-OCR)")
    print("3. Ensure 'tesseract.exe' is in your system PATH or configured in code.")
    print("------------------------------------------------\n")


def main():
    print("Setting up Attendance & Product Scanner System...")
    print("This will install all required dependencies.")
    
    response = input("Do you want to continue? (y/n): ")
    if response.lower() != 'y':
        print("Setup cancelled.")
        return
    
    try:
        install_requirements()

        
        print("\n✅ Setup completed successfully!")
        print("\nTo use the system:")
        print("1. Run 'Start Attendance Server' from your desktop.")
        print("2. Run 'Start Attendance Client' on each client computer.")
        print("\nDefault admin password: admin123")
        
    except Exception as e:
        print(f"Setup failed: {str(e)}")
        input("Press Enter to exit...")

if __name__ == "__main__":
    main()