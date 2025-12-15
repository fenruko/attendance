# scanner_client_widget.py
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import requests, base64, io, os
from PIL import Image, ImageTk
import threading

SERVER_URL = None  # Will be set by parent

class ProductScannerWidget(ttk.Frame):
    def __init__(self, parent, server_url=None):
        super().__init__(parent)
        self.server_url = server_url
        self.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        self.categories = []
        self.current_image_path = None
        self.current_image_bytes = None
        self.ocr_data = None
        self._build_ui()
        
        # Load categories if server URL is set
        if self.server_url:
            threading.Thread(target=self.load_categories, daemon=True).start()

    def _build_ui(self):
        # Create canvas + scrollbar
        canvas = tk.Canvas(self)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)
        
        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        # Mouse wheel support
        def on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        canvas.bind("<MouseWheel>", on_mousewheel)
        
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # NOW build UI inside scrollable_frame
        top = ttk.Frame(scrollable_frame)
        top.pack(fill=tk.X, padx=8, pady=8)
        ttk.Label(top, text="Product Scanner", font=("Arial", 12, "bold")).pack(side=tk.LEFT)
        ttk.Button(top, text="Upload Image", command=self.browse_file).pack(side=tk.RIGHT)

        # Image preview
        self.preview = ttk.Label(scrollable_frame)
        self.preview.pack(pady=8)

        # Editable fields frame
        fields_frame = ttk.LabelFrame(scrollable_frame, text="Product Information (Editable)", padding=10)
        fields_frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        # Create entry fields for each product attribute
        self.field_entries = {}
        fields = [
            ('name', 'Product Name'),
            ('arabic_name', 'Arabic Name (Optional)'),
            ('brand', 'Brand'),
            ('arabic_brand', 'Arabic Brand (Optional)'),
            ('barcode', 'Barcode'),
            ('sku', 'SKU'),
            ('language', 'Language')
        ]
        
        for field_key, field_label in fields:
            row = ttk.Frame(fields_frame)
            row.pack(fill=tk.X, pady=3)
            ttk.Label(row, text=f"{field_label}:", width=15).pack(side=tk.LEFT)
            entry = ttk.Entry(row, width=50)
            entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
            self.field_entries[field_key] = entry

        # *** ADD CATEGORY DROPDOWN HERE ***
        category_row = ttk.Frame(fields_frame)
        category_row.pack(fill=tk.X, pady=3)
        ttk.Label(category_row, text="Category:", width=15).pack(side=tk.LEFT)
        self.category_var = tk.StringVar()
        self.category_combo = ttk.Combobox(category_row, textvariable=self.category_var, 
                                        width=48, state="readonly")
        self.category_combo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        self.category_combo.set("-- No Category --")

        # Multi-line fields - ENGLISH FIRST (REQUIRED)
        ttk.Label(fields_frame, text="Ingredients:").pack(anchor=tk.W, pady=(10, 0))
        self.ingredients_text = tk.Text(fields_frame, height=4, width=60, wrap=tk.WORD)
        self.ingredients_text.pack(fill=tk.X, padx=5, pady=3)

        ttk.Label(fields_frame, text="Arabic Ingredients (Optional):").pack(anchor=tk.W, pady=(5, 0))
        self.arabic_ingredients_text = tk.Text(fields_frame, height=4, width=60, wrap=tk.WORD)
        self.arabic_ingredients_text.pack(fill=tk.X, padx=5, pady=3)

        ttk.Label(fields_frame, text="Notes:").pack(anchor=tk.W, pady=(5, 0))
        self.notes_text = tk.Text(fields_frame, height=3, width=60, wrap=tk.WORD)
        self.notes_text.pack(fill=tk.X, padx=5, pady=3)

        ttk.Label(fields_frame, text="Arabic Notes (Optional):").pack(anchor=tk.W, pady=(5, 0))
        self.arabic_notes_text = tk.Text(fields_frame, height=3, width=60, wrap=tk.WORD)
        self.arabic_notes_text.pack(fill=tk.X, padx=5, pady=3)

        ttk.Label(fields_frame, text="Raw OCR Text:").pack(anchor=tk.W, pady=(5, 0))
        self.raw_text = tk.Text(fields_frame, height=4, width=60, wrap=tk.WORD)
        self.raw_text.pack(fill=tk.X, padx=5, pady=3)

        # Buttons
        btn_frame = ttk.Frame(scrollable_frame)
        btn_frame.pack(fill=tk.X, pady=6, padx=8)
        
        self.ocr_btn = ttk.Button(btn_frame, text="Scan (OCR Only)", command=self._ocr_only)
        self.ocr_btn.pack(side=tk.LEFT, padx=3)
        
        self.save_btn = ttk.Button(btn_frame, text="Save to Server", command=self._save_to_server, state='disabled')
        self.save_btn.pack(side=tk.LEFT, padx=3)
        
        ttk.Button(btn_frame, text="Clear All", command=self._clear).pack(side=tk.RIGHT, padx=3)

        # Status label
        self.status_label = ttk.Label(scrollable_frame, text="", foreground="blue")
        self.status_label.pack(pady=5)

    def browse_file(self):
        path = filedialog.askopenfilename(filetypes=[("Images","*.png;*.jpg;*.jpeg;*.bmp;*.tif")])
        if not path:
            return
        self._load_image(path)

    def _load_image(self, path):
        try:
            img = Image.open(path)
            img.thumbnail((400, 400))
            self.tkimg = ImageTk.PhotoImage(img)
            self.preview.config(image=self.tkimg)
            self._clear_fields()
            self.current_image_path = path
            with open(path, "rb") as f:
                self.current_image_bytes = f.read()
            self.status_label.config(text="Image loaded. Click 'Scan (OCR Only)' to extract text.", foreground="blue")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to open image: {e}")

    def _ocr_only(self):
        """Run OCR without saving to server"""
        if not self.current_image_bytes:
            messagebox.showwarning("No image", "Please pick an image first.")
            return
        
        self.status_label.config(text="Scanning image... (30-60 seconds)", foreground="orange")
        self.ocr_btn.config(state='disabled')
        threading.Thread(target=self._ocr_bg, daemon=True).start()

    def _ocr_bg(self):
        """Background OCR processing"""
        try:
            files = {"file": ("img.jpg", self.current_image_bytes)}
            # Use a special parameter to tell server NOT to save yet
            form_data = {"ocr_only": "true"}
            resp = requests.post(f"{self.server_url}/api/upload_product", files=files, data=form_data, timeout=60)
            data = resp.json()
            
            if not data.get('success'):
                self.after(0, lambda: self._show_error(str(data.get('message'))))
                return
            
            # Store the OCR data
            self.ocr_data = data.get('product', {})
            self.after(0, self._populate_fields)
            
        except requests.exceptions.Timeout:
            self.after(0, lambda: self._show_error("Request timed out. Try a smaller image."))
        except Exception as e:
            error_msg = f"Error: {e}"
            self.after(0, lambda msg=error_msg: self._show_error(msg))

    def _populate_fields(self):
        """Fill form fields with OCR results"""
        if not self.ocr_data:
            return
        
        # Fill single-line entries
        for key, entry in self.field_entries.items():
            entry.delete(0, tk.END)
            entry.insert(0, self.ocr_data.get(key, ''))
        
        # Fill multi-line text fields
        self.ingredients_text.delete("1.0", tk.END)
        self.ingredients_text.insert("1.0", self.ocr_data.get('ingredients', ''))
        
        self.notes_text.delete("1.0", tk.END)
        self.notes_text.insert("1.0", self.ocr_data.get('notes', ''))
        
        self.raw_text.delete("1.0", tk.END)
        self.raw_text.insert("1.0", self.ocr_data.get('raw_text', ''))
        
        self.status_label.config(text="OCR complete! Edit fields if needed, then click 'Save to Server'.", foreground="green")
        self.save_btn.config(state='normal')
        self.ocr_btn.config(state='normal')

        self.arabic_ingredients_text.delete("1.0", tk.END)
        self.arabic_ingredients_text.insert("1.0", self.ocr_data.get('arabic_ingredients', ''))

        self.arabic_notes_text.delete("1.0", tk.END)
        self.arabic_notes_text.insert("1.0", self.ocr_data.get('arabic_notes', ''))

        # For single-line, add to loop if needed (but since fields list updated, it will handle)

    def _save_to_server(self):
        """Save the edited data to server"""
        if not self.ocr_data:
            messagebox.showwarning("No data", "Please scan an image first.")
            return
        
        # Collect edited values
        edited_data = {}
        for key, entry in self.field_entries.items():
            edited_data[key] = entry.get().strip()
        
        edited_data['ingredients'] = self.ingredients_text.get("1.0", tk.END).strip()
        edited_data['notes'] = self.notes_text.get("1.0", tk.END).strip()
        edited_data['raw_text'] = self.raw_text.get("1.0", tk.END).strip()
        edited_data['arabic_name'] = self.field_entries['arabic_name'].get().strip() if 'arabic_name' in self.field_entries else ''
        edited_data['arabic_brand'] = self.field_entries['arabic_brand'].get().strip() if 'arabic_brand' in self.field_entries else ''
        edited_data['arabic_ingredients'] = self.arabic_ingredients_text.get("1.0", tk.END).strip()
        edited_data['arabic_notes'] = self.arabic_notes_text.get("1.0", tk.END).strip()
        
        self.status_label.config(text="Saving to server...", foreground="blue")
        self.save_btn.config(state='disabled')
        
        threading.Thread(target=self._save_bg, args=(edited_data,), daemon=True).start()

    def load_categories(self):
        """Load categories from server"""
        try:
            response = requests.get(f"{self.server_url}/api/get_categories", timeout=5)
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    self.categories = data.get('categories', [])
                    self.after(0, self.update_category_dropdown)
        except Exception as e:
            print(f"Error loading categories: {e}")

    def update_category_dropdown(self):
        """Update the category dropdown"""
        category_list = ["-- No Category --"]
        for cat in self.categories:
            display = f"{cat.get('name_ar', '')} - {cat.get('name_en', '')}"
            category_list.append(display)
        
        self.category_combo['values'] = category_list

    def refresh_categories(self):
        """Public method to refresh categories after server URL is set"""
        if self.server_url:
            threading.Thread(target=self.load_categories, daemon=True).start()

    def _save_bg(self, data):
        """Background save to server"""
        try:
            # ADD CATEGORY ID
            category_selection = self.category_var.get()
            if category_selection != "-- No Category --":
                for cat in self.categories:
                    display = f"{cat.get('name_ar', '')} - {cat.get('name_en', '')}"
                    if display == category_selection:
                        data['category_id'] = cat.get('id')
                        break
            
            # Send edited data to server
            files = {"file": ("img.jpg", self.current_image_bytes)}
            resp = requests.post(f"{self.server_url}/api/upload_product", files=files, data=data, timeout=30)
            
            result = resp.json()
            if result.get('success'):
                product_id = result.get('product', {}).get('id')
                msg = f"Product saved successfully! ID: {product_id}"
                self.after(0, lambda: self._show_success(msg, product_id))
            else:
                error_msg = result.get('message', 'Unknown error')
                self.after(0, lambda: self._show_error(f"Save failed: {error_msg}"))
                
        except Exception as e:
            error_msg = f"Error saving to server: {e}"
            self.after(0, lambda msg=error_msg: self._show_error(msg))

    def _show_success(self, msg, product_id=None):
        self.status_label.config(text=msg, foreground="green")
        self.save_btn.config(state='normal')
        messagebox.showinfo("Success", msg)

        if product_id and messagebox.askyesno("إضافة الصورة", "هل تريد اضافه الصوره الي الصنف؟"):
            try:
                response = requests.post(
                    f"{self.server_url}/api/add_product_image",
                    files={"file": ("img.jpg", self.current_image_bytes)},
                    data={"product_id": product_id},
                    timeout=30
                )
                if response.status_code == 200 and response.json().get('success'):
                    self.status_label.config(text="Image added successfully", foreground="green")
                else:
                    self._show_error("Failed to add image")
            except Exception as e:
                self._show_error(f"Error adding image: {e}")

    def _show_error(self, msg):
        self.status_label.config(text=msg, foreground="red")
        self.ocr_btn.config(state='normal')
        self.save_btn.config(state='normal')

    def _clear_fields(self):
        """Clear all form fields"""
        for entry in self.field_entries.values():
            entry.delete(0, tk.END)
        self.ingredients_text.delete("1.0", tk.END)
        self.notes_text.delete("1.0", tk.END)
        self.raw_text.delete("1.0", tk.END)
        self.ocr_data = None
        self.save_btn.config(state='disabled')

    def _clear(self):
        """Clear everything including image"""
        self.preview.config(image='')
        self._clear_fields()
        self.current_image_path = None
        self.current_image_bytes = None
        self.status_label.config(text="")
        self.ocr_btn.config(state='normal')
