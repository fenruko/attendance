import tkinter as tk
from tkinter import ttk, messagebox
import requests
import json
import threading

class UserManagerWidget(ttk.Frame):
    def __init__(self, parent, server_url, current_user):
        super().__init__(parent)
        self.server_url = server_url
        self.current_user = current_user
        self.users = []
        self.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        self._build_ui()
        
        # FIX: Move synchronous network call to a background thread
        if self.server_url:
            threading.Thread(target=self.load_users, daemon=True).start()

    def _build_ui(self):
        # Left Side: User List
        self.paned = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        self.paned.pack(fill=tk.BOTH, expand=True)

        list_frame = ttk.LabelFrame(self.paned, text="Users Hierarchy (Drag/Move to Rank)")
        self.paned.add(list_frame, weight=1)

        cols = ('priority', 'username', 'staff')
        self.user_tree = ttk.Treeview(list_frame, columns=cols, show='headings', selectmode='browse')
        self.user_tree.heading('priority', text='Rank')
        self.user_tree.heading('username', text='Username')
        self.user_tree.heading('staff', text='Staff Linked')
        self.user_tree.column('priority', width=50, anchor='center')
        self.user_tree.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        btn_box = ttk.Frame(list_frame)
        btn_box.pack(fill=tk.X, pady=5)
        ttk.Button(btn_box, text="🔼 Move Up", command=lambda: self.move_rank(-1)).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_box, text="🔽 Move Down", command=lambda: self.move_rank(1)).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_box, text="➕ New User", command=self.add_user_dialog).pack(side=tk.RIGHT, padx=2)
        ttk.Button(btn_box, text="🗑️ Delete", command=self.delete_user).pack(side=tk.RIGHT, padx=2)

        # Right Side: Permissions Editor
        self.edit_frame = ttk.LabelFrame(self.paned, text="Permissions & Details")
        self.paned.add(self.edit_frame, weight=2)
        self.user_tree.bind("<<TreeviewSelect>>", self.on_user_select)

    def load_users(self):
        try:
            r = requests.get(f"{self.server_url}/api/get_users_detailed") # We'll add this endpoint
            if r.status_code == 200:
                self.users = r.json().get('users', [])
                self.refresh_tree()
        except: pass

    def refresh_tree(self):
        for item in self.user_tree.get_children(): self.user_tree.delete(item)
        # Sort by priority ascending
        sorted_users = sorted(self.users, key=lambda x: x['priority'])
        for u in sorted_users:
            self.user_tree.insert('', 'end', values=(u['priority'], u['username'], u.get('staff_name', 'N/A')), iid=u['id'])

    def on_user_select(self, event):
        selected = self.user_tree.selection()
        if not selected: return
        user_id = int(selected[0])
        user_data = next(u for u in self.users if u['id'] == user_id)
        self.show_permissions_editor(user_data)

    # Add this method inside the UserManagerWidget class
    # In user_manager_widget.py, modify the add_user_dialog method:

    def add_user_dialog(self):
        # First ask for admin password
        password_dialog = tk.Toplevel(self)
        password_dialog.title("Admin Authentication")
        password_dialog.geometry("300x120")
        
        ttk.Label(password_dialog, text="Enter admin password:").pack(pady=10)
        password_entry = ttk.Entry(password_dialog, show="*", width=20)
        password_entry.pack(pady=5)
        password_entry.focus_set()
        
        result = {"password": None, "cancelled": False}
        
        def verify_password():
            result["password"] = password_entry.get()
            password_dialog.destroy()
        
        def cancel():
            result["cancelled"] = True
            password_dialog.destroy()
        
        button_frame = ttk.Frame(password_dialog)
        button_frame.pack(pady=10)
        ttk.Button(button_frame, text="OK", command=verify_password).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Cancel", command=cancel).pack(side=tk.LEFT, padx=5)
        
        self.wait_window(password_dialog)
        
        if result["cancelled"] or not result["password"]:
            return
            
        try:
            r = requests.post(f"{self.server_url}/api/get_staff", 
                             json={"password": result["password"]}, timeout=5)
            if r.status_code == 200:
                data = r.json()
                if data.get('success'):
                    staff_list = data.get('data', [])
                else:
                    messagebox.showerror("Error", f"Server error: {data.get('message')}")
                    return
            else:
                messagebox.showerror("Error", f"Server error: {r.status_code}")
                return
        except Exception as e:
            messagebox.showerror("Error", f"Could not fetch staff list: {str(e)}")
            return

        dialog = NewUserDialog(self, staff_list)
        self.wait_window(dialog)
        
        if dialog.result:
            try:
                res = requests.post(f"{self.server_url}/api/add_new_user", 
                                   json=dialog.result, timeout=5)
                if res.json().get('success'):
                    messagebox.showinfo("Success", "New user account created!")
                    self.load_users()
                else:
                    messagebox.showerror("Error", res.json().get('message'))
            except Exception as e:
                messagebox.showerror("Error", f"Failed to create user: {e}")

    def delete_user(self):
        selected = self.user_tree.selection()
        if not selected:
            messagebox.showwarning("Selection", "Please select a user to delete")
            return
            
        user_id = selected[0]
        username = self.user_tree.item(user_id)['values'][1]
        
        # Prevent deleting admin
        if username == 'admin':
            messagebox.showerror("Error", "Cannot delete the root admin account")
            return
        
        # PREVENT SELF-DELETION
        if username == self.current_user.get('username'):
            messagebox.showerror("Error", "Cannot delete your own user account")
            return

        if messagebox.askyesno("Confirm", f"Are you sure you want to delete user '{username}'?"):
            try:
                r = requests.post(f"{self.server_url}/api/delete_user", json={"user_id": user_id})
                if r.json().get('success'):
                    self.load_users()
            except:
                messagebox.showerror("Error", "Delete failed")
                
    def show_permissions_editor(self, user):
        for w in self.edit_frame.winfo_children(): w.destroy()
        
        # Check if current user has power over target user
        can_edit = self.current_user['priority'] < user['priority'] or self.current_user['username'] == 'admin'
        is_root_admin = user['username'] == 'admin'

        # 1. Basic Info (Packed to TOP)
        info_f = ttk.Frame(self.edit_frame, padding=10)
        info_f.pack(side=tk.TOP, fill=tk.X)
        ttk.Label(info_f, text=f"Editing: {user['username']}", font=("Arial", 12, "bold")).grid(row=0, column=0, sticky='w')
        
        if can_edit and user['username'] != self.current_user['username']:
            btn_f = ttk.Frame(info_f)
            btn_f.grid(row=1, column=0, sticky='w', pady=5)
            ttk.Button(btn_f, text="Change Username", command=lambda: self.change_username(user)).pack(side=tk.LEFT, padx=2)
            ttk.Button(btn_f, text="Change Password", command=lambda: self.change_password(user)).pack(side=tk.LEFT, padx=2)

        # 2. Save Button (Packed to BOTTOM to ensure visibility)
        if can_edit and not is_root_admin:
            save_frame = ttk.Frame(self.edit_frame, padding=10)
            save_frame.pack(side=tk.BOTTOM, fill=tk.X)
            ttk.Button(save_frame, text="💾 Save Permissions", 
                    command=lambda: self.save_user_perms(user['id'])).pack(fill=tk.X)

        # 3. Permissions Checkboxes (Packed to fill remaining space)
        perm_f = ttk.LabelFrame(self.edit_frame, text="Tab Access Permissions", padding=10)
        perm_f.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=10, pady=5)

        # Canvas and Scrollbar Setup
        canvas = tk.Canvas(perm_f)
        scrollbar = ttk.Scrollbar(perm_f, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)

        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Mouse wheel scrolling
        def on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        
        canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", on_mousewheel))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))

        self.vars = {}
        self.permission_checkboxes = []
        
        perms = user.get('permissions', {"tabs": [], "admin_tabs": []})
        is_full_admin = perms.get('full_admin', False)

        # FULL ADMIN OPTION
        if not is_root_admin:
            full_admin_frame = ttk.Frame(scrollable_frame)
            full_admin_frame.pack(fill='x', pady=(0, 10))
            
            self.full_admin_var = tk.BooleanVar(value=is_full_admin)
            full_admin_cb = ttk.Checkbutton(full_admin_frame, variable=self.full_admin_var, 
                                            command=self.toggle_full_admin)
            full_admin_cb.pack(side=tk.LEFT)
            
            tk.Label(full_admin_frame, text="⚠️ FULL ADMIN (ALL ACCESS)", 
                    font=("Arial", 10, "bold"), fg="red").pack(side=tk.LEFT, padx=5)
            
            # Disable full admin checkbox if current user can't edit
            if not can_edit:
                full_admin_cb.config(state='disabled')
            
            ttk.Separator(scrollable_frame, orient='horizontal').pack(fill='x', pady=10)
        else:
            self.full_admin_var = tk.BooleanVar(value=False)
            tk.Label(scrollable_frame, text="🔒 ROOT ADMIN - ALL PERMISSIONS LOCKED", 
                    font=("Arial", 10, "bold"), fg="darkred").pack(anchor='w', pady=5)

        # Helper to create permission sections
        def add_section(title, items, prefix):
            ttk.Label(scrollable_frame, text=title, font=("Arial", 10, "bold")).pack(anchor='w', pady=(10, 5))
            for label, key in items:
                var = tk.BooleanVar(value=key in perms.get('tabs' if prefix == "tab_" else 'admin_tabs', []))
                cb = ttk.Checkbutton(scrollable_frame, text=label, variable=var)
                cb.pack(anchor='w', padx=20, pady=2)
                
                self.vars[f"{prefix}{key}"] = var
                self.permission_checkboxes.append(cb)

                # FIX: Determine correct initial state
                # Root admin: always disabled
                # Not editable: always disabled
                # Full admin enabled: disabled (because it overrides)
                # Otherwise: enabled
                if is_root_admin or not can_edit:
                    cb.config(state='disabled')
                elif is_full_admin:
                    cb.config(state='disabled')
                else:
                    cb.config(state='normal')

        # Main Tabs
        main_tabs = [("Attendance", "attendance"), ("Scanner", "scanner"), 
                    ("Product Manager", "product_manager"), ("Q&A", "qa")]
        add_section("Main Application Tabs:", main_tabs, "tab_")

        ttk.Separator(scrollable_frame, orient='horizontal').pack(fill='x', pady=10)

        # Admin Tabs
        admin_tabs = [("Payroll", "payroll"), ("Users/Permissions", "users"), ("Settings", "settings"), 
                    ("Staff Mgt", "staff"), ("Attendance Data", "attendance"), ("Dashboard", "dashboard"),
                    ("Shifts", "shifts"), ("Holidays", "holidays"), ("Leave", "leave"), ("Audit", "audit"),
                    ("Notes", "notes"), ("Barcodes", "barcodes"), ("Categories", "categories")]
        add_section("Admin Panel Access:", admin_tabs, "admin_")

    def toggle_full_admin(self):
        """Toggle all checkboxes when full admin is toggled"""
        is_full = self.full_admin_var.get()
        state = 'disabled' if is_full else 'normal'
        
        # Directly configure the tracked widgets
        for cb in self.permission_checkboxes:
            cb.config(state=state)

    def change_username(self, user):
        """Change a user's username"""
        new_username = tk.simpledialog.askstring("Change Username", 
                                                f"Enter new username for {user['username']}:",
                                                parent=self)
        if not new_username or not new_username.strip():
            return
        
        new_username = new_username.strip()
        
        if not messagebox.askyesno("Confirm", f"Change username from '{user['username']}' to '{new_username}'?", parent=self):
            return
        
        try:
            r = requests.post(f"{self.server_url}/api/change_username", 
                            json={"user_id": user['id'], "new_username": new_username}, timeout=5)
            if r.status_code == 200 and r.json().get('success'):
                messagebox.showinfo("Success", "Username changed successfully", parent=self)
                self.load_users()
            else:
                messagebox.showerror("Error", r.json().get('message', 'Failed to change username'), parent=self)
        except Exception as e:
            messagebox.showerror("Error", f"Failed: {str(e)}", parent=self)

    def change_password(self, user):
        """Change a user's password"""
        dialog = tk.Toplevel(self)
        dialog.title("Change Password")
        dialog.geometry("300x150")
        
        ttk.Label(dialog, text=f"New password for {user['username']}:").pack(pady=10)
        password_entry = ttk.Entry(dialog, show="*", width=30)
        password_entry.pack(pady=5)
        password_entry.focus_set()
        
        result = {"password": None}
        
        def save():
            result["password"] = password_entry.get()
            dialog.destroy()
        
        ttk.Button(dialog, text="Change Password", command=save).pack(pady=10)
        
        self.wait_window(dialog)
        
        if not result["password"] or not result["password"].strip():
            return
        
        try:
            r = requests.post(f"{self.server_url}/api/change_user_password", 
                            json={"user_id": user['id'], "new_password": result["password"]}, timeout=5)
            if r.status_code == 200 and r.json().get('success'):
                messagebox.showinfo("Success", "Password changed successfully", parent=self)
            else:
                messagebox.showerror("Error", r.json().get('message', 'Failed to change password'), parent=self)
        except Exception as e:
            messagebox.showerror("Error", f"Failed: {str(e)}", parent=self)

    def save_user_perms(self, uid):
        new_perms = {"tabs": [], "admin_tabs": [], "full_admin": False}
        
        # Check if full admin is enabled
        if self.full_admin_var.get():
            new_perms["full_admin"] = True
            # Grant all permissions
            new_perms["tabs"] = ["attendance", "scanner", "product_manager", "qa"]
            new_perms["admin_tabs"] = ["payroll", "users", "settings", "staff", "attendance", 
                                    "dashboard", "shifts", "holidays", "leave", "audit", 
                                    "notes", "barcodes", "categories"]
        else:
            # Use selected permissions
            for k, v in self.vars.items():
                if v.get():
                    if k.startswith("tab_"): 
                        new_perms["tabs"].append(k.replace("tab_", ""))
                    if k.startswith("admin_"): 
                        new_perms["admin_tabs"].append(k.replace("admin_", ""))
        
        try:
            r = requests.post(f"{self.server_url}/api/update_user_perms", 
                            json={"user_id": uid, "permissions": new_perms}, timeout=5)
            if r.json().get('success'):
                messagebox.showinfo("Success", "Permissions updated", parent=self)
                self.load_users()
        except Exception as e:
            messagebox.showerror("Error", f"Failed: {str(e)}", parent=self)

    def move_rank(self, direction):
        """Move user rank up (-1) or down (1)"""
        selected = self.user_tree.selection()
        if not selected:
            messagebox.showwarning("Selection", "Please select a user to move")
            return
        
        user_id = int(selected[0])
        
        try:
            # Send correct direction parameter to match server endpoint
            response = requests.post(
                f"{self.server_url}/api/reorder_users",
                json={
                    "user_id": user_id,
                    "direction": "up" if direction == -1 else "down"
                },
                timeout=5
            )
            
            if response.status_code == 200 and response.json().get('success'):
                self.load_users()
                messagebox.showinfo("Success", "Rank updated")
            else:
                error_msg = response.json().get('message', 'Failed to update rank')
                messagebox.showerror("Error", error_msg)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to update rank: {str(e)}")

class NewUserDialog(tk.Toplevel):
    def __init__(self, parent, staff_list):
        super().__init__(parent)
        self.title("Create New User")
        self.geometry("400x300")
        self.result = None
        
        # Staff Selection
        ttk.Label(self, text="Select Staff Member:").pack(pady=(10, 0))
        self.staff_map = {f"{s['staff_code']} - {s['name']}": s['staff_code'] for s in staff_list}
        self.staff_combo = ttk.Combobox(self, values=list(self.staff_map.keys()), state="readonly", width=40)
        self.staff_combo.pack(pady=5)
        
        # Username
        ttk.Label(self, text="New Username:").pack(pady=(10, 0))
        self.user_entry = ttk.Entry(self, width=42)
        self.user_entry.pack(pady=5)
        
        # Password
        ttk.Label(self, text="Initial Password:").pack(pady=(10, 0))
        self.pass_entry = ttk.Entry(self, width=42, show="*")
        self.pass_entry.pack(pady=5)
        
        # Buttons
        btn_frame = ttk.Frame(self)
        btn_frame.pack(pady=20)
        ttk.Button(btn_frame, text="Create Account", command=self.save).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Cancel", command=self.destroy).pack(side=tk.LEFT, padx=5)

    def save(self):
        staff_selection = self.staff_combo.get()
        username = self.user_entry.get().strip()
        password = self.pass_entry.get().strip()
        
        if not all([staff_selection, username, password]):
            messagebox.showwarning("Input Error", "All fields are required")
            return
            
        self.result = {
            "staff_code": self.staff_map[staff_selection],
            "username": username,
            "password": password,
            "priority": 10 # New users start at low rank
        }
        self.destroy()
        
