#!/usr/bin/env python3
"""
Venv Manager with:
 - Tab 1: Virtual Environments (scan home, create, delete, activate, manage packages)
 - Tab 2: Global Package Manager (view/install/uninstall packages for system Python)
 - Tab 3: Project Manager (create project folder + venv + install starter packages)

Cross-platform (Windows / Linux).
"""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
import os
import sys
import threading
import subprocess
import shutil
from pathlib import Path
import json
import time

# ---------- Utilities ----------
def is_venv_path(path: Path) -> bool:
    """تشخیص فولدر venv با بررسی وجود activate"""
    try:
        if (path / "bin" / "activate").exists() or (path / "Scripts" / "activate.bat").exists():
            return True
    except Exception:
        return False
    return False

def python_in_venv(path: Path) -> str:
    """مسیر python داخل venv به صورت cross-platform"""
    if (path / "bin" / "python").exists():
        return str(path / "bin" / "python")
    if (path / "Scripts" / "python.exe").exists():
        return str(path / "Scripts" / "python.exe")
    # fallback to system python (shouldn't generally happen)
    return sys.executable

def run_subprocess(cmd, log_fn=None, cwd=None):
    """اجرای subprocess با لاگ گرفتن خروجی زنده"""
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=cwd)
    except Exception as e:
        if log_fn:
            log_fn(f"Failed to start process: {e}")
        return False, str(e)
    output = []
    if log_fn:
        log_fn(f"Running: {' '.join(cmd)}")
    try:
        for line in proc.stdout:
            output.append(line.rstrip())
            if log_fn:
                log_fn(line.rstrip())
        proc.wait()
        return proc.returncode == 0, "\n".join(output)
    except Exception as e:
        if log_fn:
            log_fn(f"Process error: {e}")
        return False, str(e)

# ---------- Main Application ----------
class VenvManagerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Venv Manager")
        self.root.geometry("900x600")

        self.venv_paths = []  # list[Path]
        self.active_env = None  # Path or None

        self._build_ui()
        # check system and search venvs in background
        threading.Thread(target=self._initial_check_and_scan, daemon=True).start()

    def _build_ui(self):
        # Notebook
        self.nb = ttk.Notebook(self.root)
        self.nb.pack(fill="both", expand=True, padx=8, pady=8)

        # Tabs
        self.tab_venvs = ttk.Frame(self.nb)
        self.tab_global = ttk.Frame(self.nb)
        self.tab_project = ttk.Frame(self.nb)

        self.nb.add(self.tab_venvs, text="Virtual Environments")
        self.nb.add(self.tab_global, text="Global Packages")
        self.nb.add(self.tab_project, text="Project Manager")

        # Shared log area bottom
        self.log_frame = ttk.LabelFrame(self.root, text="Log")
        self.log_frame.pack(fill="both", expand=False, padx=8, pady=(0,8))
        self.log_text = tk.Text(self.log_frame, height=8, wrap="word")
        self.log_text.pack(fill="both", expand=True)
        ttk.Button(self.log_frame, text="Save Log", command=self._save_log).pack(side="right", padx=6, pady=4)

        # Build each tab
        self._build_tab_venvs()
        self._build_tab_global()
        self._build_tab_project()

    def log(self, message: str):
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        self.log_text.insert("end", f"[{timestamp}] {message}\n")
        self.log_text.see("end")

    def _save_log(self):
        file = filedialog.asksaveasfilename(defaultextension=".txt",
                                            filetypes=[("Text files","*.txt"), ("All files","*.*")],
                                            initialfile="venv_manager_log.txt")
        if file:
            with open(file, "w", encoding="utf-8") as f:
                f.write(self.log_text.get("1.0", "end"))
            messagebox.showinfo("Saved", f"Log saved to: {file}")

    # ---------------- Tab 1: Virtual Envs ----------------
    def _build_tab_venvs(self):
        # Left: list + controls
        left = ttk.Frame(self.tab_venvs)
        left.pack(side="left", fill="y", padx=8, pady=8)

        ttk.Label(left, text="Detected Virtual Environments:").pack(anchor="w")
        self.venv_listbox = tk.Listbox(left, width=40, height=20)
        self.venv_listbox.pack(side="left", fill="y")
        self.venv_listbox.bind("<Double-Button-1>", lambda e: self.activate_env())

        vscroll = ttk.Scrollbar(left, orient="vertical", command=self.venv_listbox.yview)
        vscroll.pack(side="left", fill="y")
        self.venv_listbox.config(yscrollcommand=vscroll.set)

        vbtn_frame = ttk.Frame(left)
        vbtn_frame.pack(fill="x", pady=6)
        ttk.Button(vbtn_frame, text="Refresh Scan", command=lambda: threading.Thread(target=self.search_venvs, daemon=True).start()).pack(side="left", padx=4)
        ttk.Button(vbtn_frame, text="Create Env", command=self.create_venv).pack(side="left", padx=4)
        ttk.Button(vbtn_frame, text="Delete Env", command=self.delete_venv).pack(side="left", padx=4)
        ttk.Button(vbtn_frame, text="Activate", command=self.activate_env).pack(side="left", padx=4)
        ttk.Button(vbtn_frame, text="Deactivate", command=self.deactivate_env).pack(side="left", padx=4)
        ttk.Button(vbtn_frame, text="Manage Packages", command=self.manage_packages_for_selected).pack(side="left", padx=4)

        # Right: details / status
        right = ttk.Frame(self.tab_venvs)
        right.pack(side="left", fill="both", expand=True, padx=8, pady=8)

        self.active_label = ttk.Label(right, text="Active environment: None")
        self.active_label.pack(anchor="w")

        ttk.Label(right, text="Details:").pack(anchor="w", pady=(6,0))
        self.details_text = tk.Text(right, height=10)
        self.details_text.pack(fill="both", expand=True)

    def _initial_check_and_scan(self):
        # Check python -m venv support
        self.log("Checking Python venv and pip availability...")
        try:
            subprocess.check_call([sys.executable, "-m", "venv", "--help"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.check_call([sys.executable, "-m", "pip", "--version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.log("Python venv and pip seem available.")
        except Exception as e:
            self.log(f"Warning: venv/pip check failed: {e}")
            # show user-friendly instruction
            self.root.after(10, lambda: messagebox.showwarning(
                "venv/pip missing",
                "Python venv or pip could not be verified.\n"
                "On Ubuntu install: python3-venv python3-pip\n"
                "On Windows ensure Python was installed with pip."
            ))
        # scan venvs
        self.search_venvs()

    def search_venvs(self):
        self.log("Searching for virtual environments under home directory...")
        home = Path.home()
        found = []
        # Walk home directory but avoid very deep system directories if possible
        try:
            for root_dir, dirs, files in os.walk(home):
                # small optimization: skip hidden system directories
                if any(part.startswith(".") for part in Path(root_dir).parts):
                    # still allow nested venvs; but skip heavy hidden dirs
                    pass
                # detect venv pattern
                p = Path(root_dir)
                if is_venv_path(p):
                    found.append(p)
            # sort unique by path
            unique = sorted(set(found), key=lambda p: str(p).lower())
            self.venv_paths = unique
            self._refresh_venv_listbox()
            self.log(f"Found {len(unique)} virtual environment(s).")
        except Exception as e:
            self.log(f"Error scanning venvs: {e}")

    def _refresh_venv_listbox(self):
        self.venv_listbox.delete(0, "end")
        for p in self.venv_paths:
            self.venv_listbox.insert("end", f"{p.name}    -    {p}")
        # update details if active or selected
        self._update_details_display()

    def _update_details_display(self):
        self.details_text.delete("1.0", "end")
        sel = self.venv_listbox.curselection()
        if sel:
            idx = sel[0]
            p = self.venv_paths[idx]
            details = f"Name: {p.name}\nPath: {p}\nPython: {python_in_venv(p)}\n"
            # list number of packages quickly
            try:
                ok, out = run_subprocess([python_in_venv(p), "-m", "pip", "list"], log_fn=None)
                if ok:
                    lines = out.splitlines()
                    details += f"Installed packages: {max(0, len(lines)-2)}\n"
            except Exception:
                pass
            self.details_text.insert("1.0", details)
        else:
            if self.active_env:
                self.details_text.insert("1.0", f"Active: {self.active_env}\nPython: {python_in_venv(self.active_env)}\n")
            else:
                self.details_text.insert("1.0", "No environment selected.")

    def create_venv(self):
        name = simpledialog.askstring("Create Environment", "Enter environment name:")
        if not name:
            return
        folder = filedialog.askdirectory(title="Select folder to create environment (parent folder)")
        if not folder:
            return
        folder_path = Path(folder)
        folder_path.mkdir(parents=True, exist_ok=True)
        env_path = folder_path / name
        if env_path.exists():
            messagebox.showerror("Exists", "Folder already exists. Choose another name or folder.")
            return
        self.log(f"Creating venv: {env_path}")
        threading.Thread(target=self._create_venv_thread, args=(env_path,), daemon=True).start()

    def _create_venv_thread(self, env_path: Path):
        try:
            # use --upgrade-deps to ensure pip/setuptools/wheel are present
            cmd = [sys.executable, "-m", "venv", "--clear", "--upgrade-deps", str(env_path)]
            ok, out = run_subprocess(cmd, log_fn=self.log)
            if ok:
                self.log(f"Created venv at {env_path}")
                self.venv_paths.append(env_path)
                self._refresh_venv_listbox()
            else:
                self.log(f"Failed to create venv: {out}")
                self.root.after(10, lambda: messagebox.showerror("Create venv failed", f"See log for details."))
        except Exception as e:
            self.log(f"Exception creating venv: {e}")

    def delete_venv(self):
        sel = self.venv_listbox.curselection()
        if not sel:
            messagebox.showerror("Select", "Select an environment to delete.")
            return
        idx = sel[0]
        p = self.venv_paths[idx]
        if messagebox.askyesno("Delete", f"Delete environment {p.name} ({p})?"):
            try:
                shutil.rmtree(p)
                self.log(f"Deleted {p}")
                self.venv_paths.pop(idx)
                if self.active_env and self.active_env == p:
                    self.active_env = None
                    self.active_label.config(text="Active environment: None")
                self._refresh_venv_listbox()
            except Exception as e:
                self.log(f"Failed to delete: {e}")
                messagebox.showerror("Error", f"Delete failed: {e}")

    def activate_env(self):
        sel = self.venv_listbox.curselection()
        if not sel:
            messagebox.showerror("Select", "Select an environment to activate.")
            return
        idx = sel[0]
        p = self.venv_paths[idx]
        self.active_env = p
        self.active_label.config(text=f"Active environment: {p.name} ({p})")
        self.log(f"Activated environment: {p}")
        self._update_details_display()

    def deactivate_env(self):
        if self.active_env:
            self.log(f"Deactivated environment: {self.active_env}")
            self.active_env = None
            self.active_label.config(text="Active environment: None")
        else:
            messagebox.showinfo("No active", "No environment is active.")

    def manage_packages_for_selected(self):
        sel = self.venv_listbox.curselection()
        if not sel:
            messagebox.showerror("Select", "Select an environment to manage.")
            return
        idx = sel[0]
        env = self.venv_paths[idx]
        PackageManagerWindow(self.root, env, self.log)

    # ---------------- Tab 2: Global Packages ----------------
    def _build_tab_global(self):
        frame = self.tab_global
        top = ttk.Frame(frame)
        top.pack(fill="x", padx=8, pady=8)

        ttk.Label(top, text=f"Global Python executable: {sys.executable}").pack(anchor="w")

        mid = ttk.Frame(frame)
        mid.pack(fill="both", expand=True, padx=8, pady=8)

        left = ttk.Frame(mid)
        left.pack(side="left", fill="both", expand=True)

        ttk.Label(left, text="Installed packages (global):").pack(anchor="w")
        self.global_pkg_listbox = tk.Listbox(left)
        self.global_pkg_listbox.pack(side="left", fill="both", expand=True)
        gs = ttk.Scrollbar(left, orient="vertical", command=self.global_pkg_listbox.yview)
        gs.pack(side="left", fill="y")
        self.global_pkg_listbox.config(yscrollcommand=gs.set)

        right = ttk.Frame(mid)
        right.pack(side="left", fill="y", padx=8)

        ttk.Label(right, text="Package name:").pack(anchor="w")
        self.global_pkg_entry = ttk.Entry(right)
        self.global_pkg_entry.pack(fill="x", pady=(0,6))

        ttk.Button(right, text="Install (Global)", command=self.global_install).pack(fill="x", pady=2)
        ttk.Button(right, text="Uninstall (Global)", command=self.global_uninstall).pack(fill="x", pady=2)
        ttk.Button(right, text="Refresh", command=lambda: threading.Thread(target=self.refresh_global_packages, daemon=True).start()).pack(fill="x", pady=2)
        ttk.Button(right, text="Open Site-packages", command=self.open_global_site_packages).pack(fill="x", pady=6)

        # initial refresh
        threading.Thread(target=self.refresh_global_packages, daemon=True).start()

    def refresh_global_packages(self):
        self.log("Listing global packages...")
        cmd = [sys.executable, "-m", "pip", "list", "--disable-pip-version-check"]
        ok, out = run_subprocess(cmd, log_fn=None)
        if not ok:
            self.log("Failed to list global packages; trying verbose...")
            ok, out = run_subprocess(cmd, log_fn=self.log)
        lines = out.splitlines() if out else []
        # skip header lines
        pkgs = []
        for line in lines[2:]:
            if line.strip():
                pkgs.append(line.strip())
        self.global_pkg_listbox.delete(0, "end")
        for p in pkgs:
            self.global_pkg_listbox.insert("end", p)
        self.log(f"Global packages refreshed: {len(pkgs)} items.")

    def global_install(self):
        pkg = self.global_pkg_entry.get().strip()
        if not pkg:
            messagebox.showerror("Enter", "Enter package name to install globally.")
            return
        if messagebox.askyesno("Confirm", f"Install '{pkg}' globally using {sys.executable}?"):
            threading.Thread(target=self._global_install_thread, args=(pkg,), daemon=True).start()

    def _global_install_thread(self, pkg):
        self.log(f"Installing global package: {pkg}")
        cmd = [sys.executable, "-m", "pip", "install", pkg]
        ok, out = run_subprocess(cmd, log_fn=self.log)
        if ok:
            self.log(f"Installed global: {pkg}")
        else:
            self.log(f"Failed to install global {pkg}. See log.")
        self.refresh_global_packages()

    def global_uninstall(self):
        sel = self.global_pkg_listbox.curselection()
        pkg = None
        if sel:
            pkg = self.global_pkg_listbox.get(sel[0]).split()[0]
        else:
            pkg = self.global_pkg_entry.get().strip()
        if not pkg:
            messagebox.showerror("Enter", "Select or enter package name to uninstall.")
            return
        if messagebox.askyesno("Confirm", f"Uninstall global package '{pkg}'?"):
            threading.Thread(target=self._global_uninstall_thread, args=(pkg,), daemon=True).start()

    def _global_uninstall_thread(self, pkg):
        self.log(f"Uninstalling global package: {pkg}")
        cmd = [sys.executable, "-m", "pip", "uninstall", "-y", pkg]
        ok, out = run_subprocess(cmd, log_fn=self.log)
        if ok:
            self.log(f"Uninstalled global: {pkg}")
        else:
            self.log(f"Failed to uninstall global {pkg}. See log.")
        self.refresh_global_packages()

    def open_global_site_packages(self):
        try:
            import site
            sp = site.getsitepackages()
            if sp:
                folder = sp[0]
                self.log(f"Opening site-packages: {folder}")
                if sys.platform.startswith("win"):
                    os.startfile(folder)
                elif sys.platform.startswith("linux"):
                    subprocess.Popen(["xdg-open", folder])
                else:
                    messagebox.showinfo("Path", f"Site-packages: {folder}")
            else:
                messagebox.showinfo("Not found", "Could not find site-packages path.")
        except Exception as e:
            messagebox.showerror("Error", f"Error opening site-packages: {e}")

    # ---------------- Tab 3: Project Manager ----------------
    def _build_tab_project(self):
        frame = self.tab_project
        top = ttk.Frame(frame)
        top.pack(fill="x", padx=8, pady=8)

        ttk.Label(top, text="Project name:").grid(row=0, column=0, sticky="w")
        self.project_name_entry = ttk.Entry(top)
        self.project_name_entry.grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Label(top, text="Destination folder:").grid(row=1, column=0, sticky="w", pady=(6,0))
        self.project_folder_entry = ttk.Entry(top)
        self.project_folder_entry.grid(row=1, column=1, sticky="ew", padx=6, pady=(6,0))
        ttk.Button(top, text="Browse...", command=self._browse_project_folder).grid(row=1, column=2, padx=6, pady=(6,0))

        top.columnconfigure(1, weight=1)

        # starter packages choices
        ttk.Label(frame, text="Starter packages (select):").pack(anchor="w", padx=8)
        self.starter_pkgs = ["django", "flask", "requests", "numpy", "pandas"]
        self.pkg_var = {}
        pkgs_frame = ttk.Frame(frame)
        pkgs_frame.pack(fill="x", padx=8, pady=6)
        for i, p in enumerate(self.starter_pkgs):
            var = tk.BooleanVar(value=(p in ["requests"]))  # default requests
            chk = ttk.Checkbutton(pkgs_frame, text=p, variable=var)
            chk.grid(row=0, column=i, padx=6)
            self.pkg_var[p] = var

        ttk.Button(frame, text="Create Project (create folder, venv, install pkgs)", command=self.create_project).pack(padx=8, pady=8)

    def _browse_project_folder(self):
        folder = filedialog.askdirectory(title="Select destination parent folder")
        if folder:
            self.project_folder_entry.delete(0, "end")
            self.project_folder_entry.insert(0, folder)

    def create_project(self):
        name = self.project_name_entry.get().strip()
        parent = self.project_folder_entry.get().strip()
        if not name or not parent:
            messagebox.showerror("Missing", "Enter project name and destination folder.")
            return
        project_path = Path(parent) / name
        if project_path.exists():
            messagebox.showerror("Exists", "Project folder already exists.")
            return
        # get selected pkgs
        selected = [p for p, var in self.pkg_var.items() if var.get()]
        if messagebox.askyesno("Confirm", f"Create project at {project_path} with packages: {', '.join(selected) or 'none'}?"):
            threading.Thread(target=self._create_project_thread, args=(project_path, selected), daemon=True).start()

    def _create_project_thread(self, project_path: Path, pkgs):
        try:
            self.log(f"Creating project folder: {project_path}")
            project_path.mkdir(parents=True, exist_ok=False)
            # create venv
            env_path = project_path / "venv"
            self.log(f"Creating venv at: {env_path}")
            cmd = [sys.executable, "-m", "venv", "--upgrade-deps", str(env_path)]
            ok, out = run_subprocess(cmd, log_fn=self.log)
            if not ok:
                self.log("Failed to create venv for project.")
                self.root.after(10, lambda: messagebox.showerror("Error", "Failed to create venv. See log."))
                return
            # install packages into env
            if pkgs:
                py = python_in_venv(env_path)
                for pkg in pkgs:
                    self.log(f"Installing {pkg} into project venv...")
                    ok, out = run_subprocess([py, "-m", "pip", "install", pkg], log_fn=self.log)
                    if not ok:
                        self.log(f"Failed to install {pkg} in project venv.")
            # create a simple README and .gitignore
            readme = project_path / "README.md"
            readme.write_text(f"# {project_path.name}\n\nProject created by Venv Manager.\n")
            (project_path / ".gitignore").write_text("venv/\n__pycache__/\n")
            self.log(f"Project created successfully at {project_path}")
            # optionally add to venv scan list
            if is_venv_path(env_path):
                self.venv_paths.append(env_path)
                self._refresh_venv_listbox()
        except Exception as e:
            self.log(f"Error creating project: {e}")
            self.root.after(10, lambda: messagebox.showerror("Error", f"Project creation failed: {e}"))

# ---------------- Package Manager Window ----------------
class PackageManagerWindow(tk.Toplevel):
    def __init__(self, parent, env_path: Path, log_fn):
        super().__init__(parent)
        self.env_path = env_path
        self.log = log_fn
        self.title(f"Packages - {env_path.name}")
        self.geometry("600x400")
        self._build_ui()
        threading.Thread(target=self.refresh_packages, daemon=True).start()

    def _build_ui(self):
        top = ttk.Frame(self)
        top.pack(fill="x", padx=8, pady=8)
        ttk.Label(top, text=f"Env: {self.env_path}").pack(anchor="w")

        mid = ttk.Frame(self)
        mid.pack(fill="both", expand=True, padx=8, pady=8)
        self.pkg_listbox = tk.Listbox(mid)
        self.pkg_listbox.pack(side="left", fill="both", expand=True)
        s = ttk.Scrollbar(mid, orient="vertical", command=self.pkg_listbox.yview)
        s.pack(side="left", fill="y")
        self.pkg_listbox.config(yscrollcommand=s.set)

        right = ttk.Frame(self)
        right.pack(fill="y", padx=8, pady=8)
        ttk.Label(right, text="Package name:").pack(anchor="w")
        self.pkg_entry = ttk.Entry(right)
        self.pkg_entry.pack(fill="x", pady=(0,8))
        ttk.Button(right, text="Install (online)", command=self.install_package).pack(fill="x", pady=2)
        ttk.Button(right, text="Uninstall", command=self.uninstall_package).pack(fill="x", pady=2)
        ttk.Button(right, text="Refresh", command=lambda: threading.Thread(target=self.refresh_packages, daemon=True).start()).pack(fill="x", pady=6)
        ttk.Button(right, text="Open environment folder", command=self.open_env_folder).pack(fill="x", pady=2)

    def python_exec(self):
        return python_in_venv(self.env_path)

    def refresh_packages(self):
        self.log(f"Listing packages in {self.env_path}")
        py = self.python_exec()
        ok, out = run_subprocess([py, "-m", "pip", "list", "--disable-pip-version-check"], log_fn=None)
        if not ok:
            # try verbose logging
            ok, out = run_subprocess([py, "-m", "pip", "list"], log_fn=self.log)
        lines = out.splitlines() if out else []
        pkgs = []
        for line in lines[2:]:
            if line.strip():
                pkgs.append(line.strip())
        self.pkg_listbox.delete(0, "end")
        for p in pkgs:
            self.pkg_listbox.insert("end", p)
        self.log(f"Refreshed packages ({len(pkgs)}) in {self.env_path.name}")

    def install_package(self):
        pkg = self.pkg_entry.get().strip()
        if not pkg:
            messagebox.showerror("Enter", "Enter package name to install.")
            return
        threading.Thread(target=self._install_thread, args=(pkg,), daemon=True).start()

    def _install_thread(self, pkg):
        py = self.python_exec()
        self.log(f"Installing {pkg} into {self.env_path} ...")
        ok, out = run_subprocess([py, "-m", "pip", "install", pkg], log_fn=self.log)
        if ok:
            self.log(f"Installed {pkg} into {self.env_path.name}")
        else:
            self.log(f"Failed to install {pkg} into {self.env_path.name}")
        self.refresh_packages()

    def uninstall_package(self):
        sel = self.pkg_listbox.curselection()
        if not sel:
            messagebox.showerror("Select", "Select a package to uninstall.")
            return
        pkg = self.pkg_listbox.get(sel[0]).split()[0]
        if messagebox.askyesno("Confirm", f"Uninstall {pkg} from {self.env_path.name}?"):
            threading.Thread(target=self._uninstall_thread, args=(pkg,), daemon=True).start()

    def _uninstall_thread(self, pkg):
        py = self.python_exec()
        self.log(f"Uninstalling {pkg} from {self.env_path} ...")
        ok, out = run_subprocess([py, "-m", "pip", "uninstall", "-y", pkg], log_fn=self.log)
        if ok:
            self.log(f"Uninstalled {pkg} from {self.env_path.name}")
        else:
            self.log(f"Failed to uninstall {pkg} from {self.env_path.name}")
        self.refresh_packages()

    def open_env_folder(self):
        try:
            folder = str(self.env_path)
            if sys.platform.startswith("win"):
                os.startfile(folder)
            elif sys.platform.startswith("linux"):
                subprocess.Popen(["xdg-open", folder])
            else:
                messagebox.showinfo("Path", folder)
        except Exception as e:
            messagebox.showerror("Error", f"Could not open folder: {e}")

# ---------------- Entry point ----------------
def main():
    root = tk.Tk()
    style = ttk.Style(root)
    try:
        style.theme_use('clam')
    except Exception:
        pass
    app = VenvManagerApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
