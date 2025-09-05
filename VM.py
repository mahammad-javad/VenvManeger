import tkinter as tk
from tkinter import messagebox, simpledialog, filedialog
import os
import subprocess
import sys
import threading
from pathlib import Path
import shutil

class VenvManagerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Venv Manager")
        self.venv_paths = []

        self.setup_ui()

        threading.Thread(target=self.check_system).start()

    def setup_ui(self):
        venv_frame = tk.LabelFrame(self.root, text="Virtual Environments")
        venv_frame.pack(fill="both", expand=True, padx=10, pady=5)

        self.venv_listbox = tk.Listbox(venv_frame)
        self.venv_listbox.pack(side="left", fill="both", expand=True)
        scrollbar = tk.Scrollbar(venv_frame, command=self.venv_listbox.yview)
        scrollbar.pack(side="right", fill="y")
        self.venv_listbox.config(yscrollcommand=scrollbar.set)

        btn_frame = tk.Frame(self.root)
        btn_frame.pack(pady=5)

        tk.Button(btn_frame, text="Create Env", command=self.create_venv).pack(side="left", padx=5)
        tk.Button(btn_frame, text="Delete Env", command=self.delete_venv).pack(side="left", padx=5)
        tk.Button(btn_frame, text="Manage Packages", command=self.manage_packages).pack(side="left", padx=5)
        tk.Button(btn_frame, text="Refresh List", command=self.search_venvs).pack(side="left", padx=5)

        self.log_text = tk.Text(self.root, height=10)
        self.log_text.pack(fill="both", padx=10, pady=5)

    def log(self, message):
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)

    def check_system(self):
        """چک کردن پشتیبانی venv و pip"""
        self.log("Checking system for Python venv support...")
        try:
            subprocess.check_call([sys.executable, "-m", "venv", "--help"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.check_call([sys.executable, "-m", "pip", "--version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.log("Python venv and pip are available.")
        except subprocess.CalledProcessError:
            self.log("venv or pip not available. Please install them.")
            messagebox.showerror("Error", "Python venv or pip not available.\nUbuntu: sudo apt install python3-venv python3-pip")
        self.search_venvs()

    def search_venvs(self):
        """جستجو محیط‌های مجازی در Home"""
        self.log("Searching for virtual environments...")
        home_path = Path.home()
        found = []

        for root_dir, dirs, files in os.walk(home_path):
            if "bin" in dirs or "Scripts" in dirs:
                path = Path(root_dir)
                if (path / "bin" / "activate").exists() or (path / "Scripts" / "activate.bat").exists():
                    found.append(path)
        self.venv_paths = found
        self.refresh_venv_list()
        self.log(f"Found {len(found)} virtual environment(s).")

    def refresh_venv_list(self):
        self.venv_listbox.delete(0, tk.END)
        for path in self.venv_paths:
            self.venv_listbox.insert(tk.END, path.name)

    def create_venv(self):
        name = simpledialog.askstring("Create Env", "Enter environment name:")
        if not name:
            return

        folder = filedialog.askdirectory(title="Select folder to create environment")
        if not folder:
            return

        env_path = Path(folder) / name
        if env_path.exists():
            messagebox.showerror("Error", "Environment already exists!")
            return

        self.log(f"Creating environment '{name}'...")
        threading.Thread(target=self._create_venv_thread, args=(env_path,)).start()

    def _create_venv_thread(self, path):
        try:
            subprocess.check_call([sys.executable, "-m", "venv", str(path)])
            self.log(f"Environment '{path.name}' created successfully.")
            self.venv_paths.append(path)
            self.refresh_venv_list()
        except subprocess.CalledProcessError as e:
            self.log(f"Error creating environment: {e}")
            messagebox.showerror("Error", f"Failed to create environment: {e}")

    def delete_venv(self):
        selection = self.venv_listbox.curselection()
        if not selection:
            messagebox.showerror("Error", "Select an environment first!")
            return
        env_path = self.venv_paths[selection[0]]
        if messagebox.askyesno("Delete", f"Are you sure to delete '{env_path.name}'?"):
            shutil.rmtree(env_path)
            self.log(f"Environment '{env_path.name}' deleted.")
            self.venv_paths.pop(selection[0])
            self.refresh_venv_list()

    def manage_packages(self):
        selection = self.venv_listbox.curselection()
        if not selection:
            messagebox.showerror("Error", "Select an environment first!")
            return
        env_path = self.venv_paths[selection[0]]
        PackageManager(self.root, env_path, self.log)


class PackageManager(tk.Toplevel):
    def __init__(self, root, env_path, log_callback):
        super().__init__(root)
        self.title(f"Manage Packages - {env_path.name}")
        self.env_path = env_path
        self.log = log_callback
        self.setup_ui()
        self.refresh_packages()

    def setup_ui(self):
        frame = tk.Frame(self)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        self.pkg_listbox = tk.Listbox(frame, width=50)
        self.pkg_listbox.pack(side="left", fill="both", expand=True)
        scrollbar = tk.Scrollbar(frame, command=self.pkg_listbox.yview)
        scrollbar.pack(side="right", fill="y")
        self.pkg_listbox.config(yscrollcommand=scrollbar.set)

        tk.Label(self, text="Package name:").pack()
        self.pkg_entry = tk.Entry(self)
        self.pkg_entry.pack(padx=5, pady=5)

        btn_frame = tk.Frame(self)
        btn_frame.pack(pady=5)
        tk.Button(btn_frame, text="Install Online", command=self.install_package).pack(side="left", padx=5)
        tk.Button(btn_frame, text="Uninstall", command=self.uninstall_package).pack(side="left", padx=5)
        tk.Button(btn_frame, text="Refresh", command=self.refresh_packages).pack(side="left", padx=5)

    def _python_executable(self):
        if (self.env_path / "bin" / "python").exists():
            return str(self.env_path / "bin" / "python")
        return str(self.env_path / "Scripts" / "python.exe")

    def refresh_packages(self):
        threading.Thread(target=self._refresh_packages_thread).start()

    def _refresh_packages_thread(self):
        try:
            output = subprocess.check_output([self._python_executable(), "-m", "pip", "list"], text=True)
            self.pkg_listbox.delete(0, tk.END)
            for line in output.splitlines()[2:]:
                self.pkg_listbox.insert(tk.END, line)
        except subprocess.CalledProcessError as e:
            self.log(f"Error listing packages: {e}")

    def install_package(self):
        pkg = self.pkg_entry.get().strip()
        if not pkg:
            messagebox.showerror("Error", "Enter a package name!")
            return
        threading.Thread(target=self._install_package_thread, args=(pkg,)).start()

    def _install_package_thread(self, pkg):
        try:
            self.log(f"Installing '{pkg}'...")
            subprocess.check_call([self._python_executable(), "-m", "pip", "install", pkg])
            self.log(f"Package '{pkg}' installed.")
            self.refresh_packages()
        except subprocess.CalledProcessError as e:
            self.log(f"Error installing package: {e}")

    def uninstall_package(self):
        selection = self.pkg_listbox.curselection()
        if not selection:
            messagebox.showerror("Error", "Select a package first!")
            return
        pkg = self.pkg_listbox.get(selection[0]).split()[0]
        threading.Thread(target=self._uninstall_package_thread, args=(pkg,)).start()

    def _uninstall_package_thread(self, pkg):
        try:
            self.log(f"Uninstalling '{pkg}'...")
            subprocess.check_call([self._python_executable(), "-m", "pip", "uninstall", "-y", pkg])
            self.log(f"Package '{pkg}' uninstalled.")
            self.refresh_packages()
        except subprocess.CalledProcessError as e:
            self.log(f"Error uninstalling package: {e}")


if __name__ == "__main__":
    root = tk.Tk()
    app = VenvManagerApp(root)
    root.mainloop()
