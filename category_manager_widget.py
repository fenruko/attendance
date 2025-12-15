# ============================================
# NEW FILE: category_manager_widget.py
# ============================================
# Simple standalone widget to manage categories
# Can be added as a new tab in the admin notebook

import tkinter as tk
from tkinter import ttk, messagebox
import requests
import threading

class CategoryManagerWidget(ttk.Frame):
    def __init__(self, parent, server_url=None):
        super().__init__(parent)
        self.server_url = server_url
        self.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        self.categories = []
        self._build_ui()
        self.load_categories()

    def _build_ui(self):
        # Title
        title = ttk.Label(self, text="إدارة المجموعات العلمية", font=("Arial", 14, "bold"))
        title.pack(pady=10)
        
        # Buttons
        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill=tk.X, pady=5)
        
        ttk.Button(btn_frame, text="Add Category", command=self.add_category).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Edit Category", command=self.edit_category).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Delete Category", command=self.delete_category).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Refresh", command=self.load_categories).pack(side=tk.LEFT, padx=5)
        
        # Category list
        list_frame = ttk.Frame(self)
        list_frame.pack(fill=tk.BOTH, expand=True, pady=5)
        
        columns = ('id', 'name_ar', 'name_en', 'description')
        self.category_tree = ttk.Treeview(list_frame, columns=columns, show='headings')
        self.category_tree.heading('id', text='ID')
        self.category_tree.heading('name_ar', text='Arabic Name')
        self.category_tree.heading('name_en', text='English Name')
        self.category_tree.heading('description', text='Description')
        
        self.category_tree.column('id', width=50)
        self.category_tree.column('name_ar', width=200)
        self.category_tree.column('name_en', width=200)
        self.category_tree.column('description', width=300)
        
        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.category_tree.yview)
        self.category_tree.configure(yscrollcommand=scrollbar.set)
        
        self.category_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Status
        self.status_label = ttk.Label(self, text="", foreground="blue")
        self.status_label.pack(pady=5)

    def load_categories(self):
        """Load categories from server"""
        if not self.server_url:
            return
        
        try:
            response = requests.get(f"{self.server_url}/api/get_categories", timeout=5)
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    self.categories = data.get('categories', [])
                    self.display_categories()
                    self.status_label.config(text=f"Loaded {len(self.categories)} categories", foreground="green")
                else:
                    self.status_label.config(text="Failed to load categories", foreground="red")
            else:
                self.status_label.config(text=f"Server error: {response.status_code}", foreground="red")
        except Exception as e:
            self.status_label.config(text=f"Error: {str(e)}", foreground="red")

    def display_categories(self):
        """Display categories in tree"""
        # Clear existing
        for item in self.category_tree.get_children():
            self.category_tree.delete(item)
        
        # Add categories
        for cat in self.categories:
            self.category_tree.insert('', 'end', values=(
                cat.get('id'),
                cat.get('name_ar', ''),
                cat.get('name_en', ''),
                cat.get('description', '')
            ))

    def add_category(self):
        """Add new category"""
        dialog = CategoryDialog(self, title="Add Category")
        self.wait_window(dialog)
        
        if dialog.result:
            try:
                response = requests.post(
                    f"{self.server_url}/api/add_category",
                    json=dialog.result,
                    timeout=5
                )
                if response.status_code == 200:
                    data = response.json()
                    if data.get('success'):
                        self.status_label.config(text="Category added successfully", foreground="green")
                        self.load_categories()
                    else:
                        messagebox.showerror("Error", data.get('message', 'Failed to add category'))
                else:
                    messagebox.showerror("Error", f"Server error: {response.status_code}")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to add category: {str(e)}")

    def edit_category(self):
        """Edit selected category"""
        selection = self.category_tree.selection()
        if not selection:
            messagebox.showwarning("No Selection", "Please select a category to edit")
            return
        
        item = self.category_tree.item(selection[0])
        category_id = item['values'][0]
        
        # Find the category
        category = None
        for cat in self.categories:
            if cat.get('id') == category_id:
                category = cat
                break
        
        if not category:
            return
        
        dialog = CategoryDialog(self, title="Edit Category", initial_data=category)
        self.wait_window(dialog)
        
        if dialog.result:
            dialog.result['category_id'] = category_id
            
            try:
                response = requests.post(
                    f"{self.server_url}/api/update_category",
                    json=dialog.result,
                    timeout=5
                )
                if response.status_code == 200:
                    data = response.json()
                    if data.get('success'):
                        self.status_label.config(text="Category updated successfully", foreground="green")
                        self.load_categories()
                    else:
                        messagebox.showerror("Error", data.get('message', 'Failed to update category'))
                else:
                    messagebox.showerror("Error", f"Server error: {response.status_code}")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to update category: {str(e)}")

    def delete_category(self):
        """Delete selected category"""
        selection = self.category_tree.selection()
        if not selection:
            messagebox.showwarning("No Selection", "Please select a category to delete")
            return
        
        item = self.category_tree.item(selection[0])
        category_id = item['values'][0]
        category_name = item['values'][1]
        
        if not messagebox.askyesno("Confirm Delete", f"Are you sure you want to delete '{category_name}'?"):
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/delete_category",
                json={"category_id": category_id},
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    self.status_label.config(text="Category deleted successfully", foreground="green")
                    self.load_categories()
                else:
                    messagebox.showerror("Error", data.get('message', 'Failed to delete category'))
            else:
                messagebox.showerror("Error", f"Server error: {response.status_code}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to delete category: {str(e)}")


class CategoryDialog(tk.Toplevel):
    """Dialog for adding/editing categories"""
    def __init__(self, parent, title="Category", initial_data=None):
        super().__init__(parent)
        self.title(title)
        self.geometry("400x250")
        self.resizable(False, False)
        
        self.result = None
        
        # English name
        ttk.Label(self, text="English Name:").pack(anchor=tk.W, padx=10, pady=(10, 0))
        self.name_en_var = tk.StringVar()
        ttk.Entry(self, textvariable=self.name_en_var, width=50).pack(padx=10, pady=5)
        
        # Arabic name
        ttk.Label(self, text="Arabic Name:").pack(anchor=tk.W, padx=10)
        self.name_ar_var = tk.StringVar()
        ttk.Entry(self, textvariable=self.name_ar_var, width=50).pack(padx=10, pady=5)
        
        # Description
        ttk.Label(self, text="Description:").pack(anchor=tk.W, padx=10)
        self.desc_text = tk.Text(self, height=4, width=50, wrap=tk.WORD)
        self.desc_text.pack(padx=10, pady=5)
        
        # Buttons
        btn_frame = ttk.Frame(self)
        btn_frame.pack(pady=10)
        ttk.Button(btn_frame, text="Save", command=self.save).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Cancel", command=self.destroy).pack(side=tk.LEFT, padx=5)
        
        # Load initial data if editing
        if initial_data:
            self.name_en_var.set(initial_data.get('name_en', ''))
            self.name_ar_var.set(initial_data.get('name_ar', ''))
            self.desc_text.insert("1.0", initial_data.get('description', ''))

    def save(self):
        name_en = self.name_en_var.get().strip()
        name_ar = self.name_ar_var.get().strip()
        
        if not name_en or not name_ar:
            messagebox.showwarning("Missing Data", "Both English and Arabic names are required")
            return
        
        self.result = {
            'name_en': name_en,
            'name_ar': name_ar,
            'description': self.desc_text.get("1.0", tk.END).strip()
        }
        self.destroy()


# ============================================
# TO ADD TO client.py (in admin notebook):
# ============================================
# In setup_admin_tab(), add this new tab:

# from category_manager_widget import CategoryManagerWidget

# self.category_manager_tab = ttk.Frame(self.admin_notebook)
# self.admin_notebook.add(self.category_manager_tab, text="Categories")
# CategoryManagerWidget(self.category_manager_tab, server_url=self.server_url)