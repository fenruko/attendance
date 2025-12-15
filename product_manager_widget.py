# product_manager_widget.py
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import requests
import threading
import io
import os
from PIL import Image, ImageTk

class ProductManagerWidget(ttk.Frame):
    def __init__(self, parent, server_url=None):
        super().__init__(parent)
        self.server_url = server_url
        self.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        self.current_product = None
        self.product_images = []
        self._build_ui()
        self.categories = []

        # FIX: Move network calls to a background thread
        if self.server_url:
            threading.Thread(target=self.load_products, daemon=True).start()
            threading.Thread(target=self.load_categories, daemon=True).start()

    # ADD this method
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
                    self.update_category_dropdown()
        except Exception as e:
            print(f"Error loading categories: {e}")

    def update_category_dropdown(self):
        """Update the category dropdown"""
        if not hasattr(self, 'category_combo'):
            return
        
        category_list = ["-- No Category --"]
        for cat in self.categories:
            display = f"{cat.get('name_ar', '')} - {cat.get('name_en', '')}"
            category_list.append(display)
        
        self.category_combo['values'] = category_list

    def _build_ui(self):
        # Main container with paned window
        self.paned = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        self.paned.pack(fill=tk.BOTH, expand=True)
        
        # Left panel - Product list
        left_frame = ttk.Frame(self.paned)
        self.paned.add(left_frame, weight=1)
        
        # Search bar
        search_frame = ttk.Frame(left_frame)
        search_frame.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(search_frame, text="Search:").pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(search_frame, textvariable=self.search_var)
        search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        search_entry.bind('<KeyRelease>', self.on_search)
        ttk.Button(search_frame, text="Search", command=self.on_search).pack(side=tk.RIGHT)
        
        # Product list
        list_frame = ttk.Frame(left_frame)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.product_tree = ttk.Treeview(list_frame, columns=('id', 'name', 'brand'), show='headings')
        self.product_tree.heading('id', text='ID')
        self.product_tree.heading('name', text='Name')
        self.product_tree.heading('brand', text='Brand')
        self.product_tree.column('id', width=50)
        self.product_tree.column('name', width=200)
        self.product_tree.column('brand', width=150)
        self.product_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.product_tree.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.product_tree.configure(yscrollcommand=scrollbar.set)
        self.product_tree.bind('<<TreeviewSelect>>', self.on_product_select)
        
        # Buttons
        btn_frame = ttk.Frame(left_frame)
        btn_frame.pack(fill=tk.X, padx=5, pady=5)
        ttk.Button(btn_frame, text="Delete Product", command=self.delete_product).pack(side=tk.RIGHT, padx=5)
        ttk.Button(btn_frame, text="Refresh", command=self.load_products).pack(side=tk.RIGHT, padx=5)
        
        # Right panel with canvas for scrolling
        right_canvas = tk.Canvas(self.paned)
        right_scroll = ttk.Scrollbar(self.paned, orient=tk.VERTICAL, command=right_canvas.yview)
        right_frame = ttk.Frame(right_canvas)
        
        right_frame.bind("<Configure>", lambda e: right_canvas.configure(scrollregion=right_canvas.bbox("all")))
        right_canvas.create_window((0, 0), window=right_frame, anchor="nw")
        right_canvas.configure(yscrollcommand=right_scroll.set)
        
        def on_mousewheel(event):
            try:
                right_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
            except tk.TclError:
                # Canvas might be destroyed, ignore
                pass
        right_canvas.bind("<MouseWheel>", on_mousewheel)
        
        self.paned.add(right_canvas, weight=2)
        
        # Product info
        info_frame = ttk.LabelFrame(right_frame, text="Product Information")
        info_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # Fields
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
            row = ttk.Frame(info_frame)
            row.pack(fill=tk.X, pady=3)
            ttk.Label(row, text=f"{field_label}:", width=15).pack(side=tk.LEFT)
            entry = ttk.Entry(row, width=50)
            entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
            self.field_entries[field_key] = entry

        # ADD CATEGORY DROPDOWN HERE
        category_row = ttk.Frame(info_frame)
        category_row.pack(fill=tk.X, pady=3)
        ttk.Label(category_row, text="المجموعة العلمية:", width=15).pack(side=tk.LEFT)
        self.category_var = tk.StringVar()
        self.category_combo = ttk.Combobox(category_row, textvariable=self.category_var, 
                                          width=48, state="readonly")
        self.category_combo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        self.category_combo.set("-- No Category --")
        
        # Multi-line fields - ENGLISH FIRST
        ttk.Label(info_frame, text="Ingredients:").pack(anchor=tk.W, pady=(10, 0))
        self.ingredients_text = tk.Text(info_frame, height=4, width=60, wrap=tk.WORD)
        self.ingredients_text.pack(fill=tk.X, padx=5, pady=3)

        ttk.Label(info_frame, text="Arabic Ingredients (Optional):").pack(anchor=tk.W, pady=(5, 0))
        self.arabic_ingredients_text = tk.Text(info_frame, height=4, width=60, wrap=tk.WORD)
        self.arabic_ingredients_text.pack(fill=tk.X, padx=5, pady=3)

        ttk.Label(info_frame, text="Arabic Notes (Optional):").pack(anchor=tk.W, pady=(5, 0))
        self.arabic_notes_text = tk.Text(info_frame, height=3, width=60, wrap=tk.WORD)
        self.arabic_notes_text.pack(fill=tk.X, padx=5, pady=3)

        ttk.Label(info_frame, text="Notes:").pack(anchor=tk.W, pady=(5, 0))
        self.notes_text = tk.Text(info_frame, height=3, width=60, wrap=tk.WORD)
        self.notes_text.pack(fill=tk.X, padx=5, pady=3)

        # Save button
        
        # Save button
        ttk.Button(info_frame, text="Save Changes", command=self.save_product).pack(pady=10)
        
        # Product images - SCROLLABLE
        images_frame = ttk.LabelFrame(right_frame, text="Product Images")
        images_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Image controls
        img_controls = ttk.Frame(images_frame)
        img_controls.pack(fill=tk.X)
        ttk.Button(img_controls, text="Add Image", command=self.add_image).pack(side=tk.LEFT, padx=5)
        ttk.Button(img_controls, text="Delete Selected", command=self.delete_image).pack(side=tk.LEFT, padx=5)
        
        # Image listbox
        list_frame = ttk.Frame(images_frame)
        list_frame.pack(fill=tk.X, pady=5)
        ttk.Label(list_frame, text="Images:").pack(side=tk.LEFT)
        self.image_listbox = tk.Listbox(list_frame, height=4, width=40)
        self.image_listbox.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        self.image_listbox.bind('<<ListboxSelect>>', self.on_image_select)
        img_list_scroll = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.image_listbox.yview)
        img_list_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.image_listbox.configure(yscrollcommand=img_list_scroll.set)
        
        # Zoom controls
        zoom_frame = ttk.Frame(images_frame)
        zoom_frame.pack(fill=tk.X)
        ttk.Button(zoom_frame, text="Zoom In", command=self.zoom_in).pack(side=tk.LEFT, padx=5)
        ttk.Button(zoom_frame, text="Zoom Out", command=self.zoom_out).pack(side=tk.LEFT, padx=5)
        ttk.Button(zoom_frame, text="Reset Zoom", command=self.reset_zoom).pack(side=tk.LEFT, padx=5)
        
        # Image canvas with scrollbars - FIXED
        canvas_frame = ttk.Frame(images_frame)
        canvas_frame.pack(fill=tk.BOTH, expand=True)
        
        # Create canvas with proper scrollbar setup
        self.image_canvas = tk.Canvas(canvas_frame, bg='white', height=400)
        h_scrollbar = ttk.Scrollbar(canvas_frame, orient=tk.HORIZONTAL, command=self.image_canvas.xview)
        v_scrollbar = ttk.Scrollbar(canvas_frame, orient=tk.VERTICAL, command=self.image_canvas.yview)
        
        self.image_canvas.configure(xscrollcommand=h_scrollbar.set, yscrollcommand=v_scrollbar.set)
        self.image_canvas.grid(row=0, column=0, sticky='nsew')
        v_scrollbar.grid(row=0, column=1, sticky='ns')
        h_scrollbar.grid(row=1, column=0, sticky='ew')
        canvas_frame.grid_rowconfigure(0, weight=1)
        canvas_frame.grid_columnconfigure(0, weight=1)
        
        # Bind mouse events for panning
        self.image_canvas.bind("<ButtonPress-1>", self.on_mouse_down)
        self.image_canvas.bind("<B1-Motion>", self.on_mouse_drag)
        self.image_canvas.bind("<MouseWheel>", self.on_canvas_mousewheel)
        
        # Variables for zoom and pan
        self.zoom_level = 1.0
        self.pan_start_x = 0
        self.pan_start_y = 0
        self.current_image_index = -1
        self.photo = None  # Store PhotoImage reference
        self.canvas_image_id = None  # Store canvas image ID
        
        # Status label
        self.status_label = ttk.Label(right_frame, text="")
        self.status_label.pack(fill=tk.X, padx=5, pady=5)

    def on_canvas_mousewheel(self, event):
        """Handle mouse wheel for zooming in/out on the image canvas"""
        # Ensure there is an image loaded before attempting to zoom
        if not hasattr(self, 'current_image_index') or self.current_image_index < 0:
            return

        # Check for standard mouse wheel delta (Windows/Linux)
        if event.delta:
            if event.delta > 0:
                self.zoom_in()
            else:
                self.zoom_out()
        # Check for button-based mouse wheel event (Mac/other systems)
        elif event.num in (4, 5):
            if event.num == 4:
                self.zoom_in()
            else:
                self.zoom_out()

    

    def load_products(self):
        """Load all products from server"""
        try:
            response = requests.get(f"{self.server_url}/api/list_products")
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    # Clear existing items
                    for item in self.product_tree.get_children():
                        self.product_tree.delete(item)
                    
                    # Add products to tree
                    for product in data.get('products', []):
                        self.product_tree.insert('', 'end', values=(
                            product.get('id'),
                            product.get('name', ''),
                            product.get('brand', '')
                        ))
                    self.status_label.config(text=f"Loaded {len(data.get('products', []))} products")
                else:
                    self.status_label.config(text=f"Error: {data.get('message', 'Unknown error')}")
            else:
                self.status_label.config(text=f"Server error: {response.status_code}")
        except Exception as e:
            self.status_label.config(text=f"Error loading products: {str(e)}")

    def on_search(self, event=None):
        """Search products based on search field"""
        search_term = self.search_var.get().strip()
        if not search_term:
            self.load_products()
            return
            
        try:
            response = requests.post(
                f"{self.server_url}/api/query_product",
                json={"q": search_term}
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    # Clear existing items
                    for item in self.product_tree.get_children():
                        self.product_tree.delete(item)
                    
                    # Add search results to tree
                    for product in data.get('results', []):
                        self.product_tree.insert('', 'end', values=(
                            product.get('id'),
                            product.get('name', ''),
                            product.get('brand', '')
                        ))
                    self.status_label.config(text=f"Found {len(data.get('results', []))} products")
                else:
                    self.status_label.config(text=f"Error: {data.get('message', 'Unknown error')}")
            else:
                self.status_label.config(text=f"Server error: {response.status_code}")
        except Exception as e:
            self.status_label.config(text=f"Error searching products: {str(e)}")

    def on_product_select(self, event):
        """Handle product selection"""
        selection = self.product_tree.selection()
        if not selection:
            return
            
        product_id = self.product_tree.item(selection[0])['values'][0]
        self.load_product_details(product_id)

    def load_product_details(self, product_id):
        """Load product details from server"""
        try:
            response = requests.post(
                f"{self.server_url}/api/get_product",
                json={"product_id": product_id}
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    self.current_product = data.get('product')
                    self.product_images = data.get('images', [])
                    
                    # Fill form fields
                    for key, entry in self.field_entries.items():
                        entry.delete(0, tk.END)
                        value = self.current_product.get(key, '')
                        entry.insert(0, str(value) if value is not None else '')
                    
                    # Clear and fill ingredients (English) - handle None and empty cases
                    self.ingredients_text.delete("1.0", tk.END)
                    ingredients = self.current_product.get('ingredients') or ''
                    if ingredients and isinstance(ingredients, str) and ingredients.strip():
                        self.ingredients_text.insert("1.0", ingredients.strip())
                    
                    # Clear and fill notes (English) - handle None and empty cases
                    self.notes_text.delete("1.0", tk.END)
                    notes = self.current_product.get('notes') or ''
                    if notes and isinstance(notes, str) and notes.strip():
                        self.notes_text.insert("1.0", notes.strip())

                    # Clear and fill Arabic ingredients - handle None and empty cases
                    self.arabic_ingredients_text.delete("1.0", tk.END)
                    arabic_ingredients = self.current_product.get('arabic_ingredients') or ''
                    if arabic_ingredients and isinstance(arabic_ingredients, str) and arabic_ingredients.strip():
                        self.arabic_ingredients_text.insert("1.0", arabic_ingredients.strip())

                    # Clear and fill Arabic notes - handle None and empty cases
                    self.arabic_notes_text.delete("1.0", tk.END)
                    arabic_notes = self.current_product.get('arabic_notes') or ''
                    if arabic_notes and isinstance(arabic_notes, str) and arabic_notes.strip():
                        self.arabic_notes_text.insert("1.0", arabic_notes.strip())
                    
                    # SET CATEGORY
                    category_id = self.current_product.get('category_id')
                    if category_id:
                        for cat in self.categories:
                            if cat.get('id') == category_id:
                                display = f"{cat.get('name_ar', '')} - {cat.get('name_en', '')}"
                                self.category_var.set(display)
                                break
                    else:
                        self.category_var.set("-- No Category --")

                    # Populate image listbox
                    self.image_listbox.delete(0, tk.END)
                    for i, img in enumerate(self.product_images):
                        label = f"Image {i+1}" + (" (Primary)" if img.get('is_primary') else "")
                        self.image_listbox.insert(tk.END, label)
                    
                    # Select first image
                    if self.product_images:
                        self.image_listbox.selection_set(0)
                        self.current_image_index = 0
                        self.display_image()
                    else:
                        self.image_canvas.delete("all")
                        self.current_image_index = -1
                    
                    self.status_label.config(text=f"Loaded product: {self.current_product.get('name', 'Unknown')}")
                else:
                    self.status_label.config(text=f"Error: {data.get('message', 'Unknown error')}")
            else:
                self.status_label.config(text=f"Server error: {response.status_code}")
        except Exception as e:
            self.status_label.config(text=f"Error loading product details: {str(e)}")

    def on_image_select(self, event):
        """Handle image selection from listbox"""
        selection = self.image_listbox.curselection()
        if not selection:
            return
        self.current_image_index = selection[0]
        self.display_image()

    # UPDATE save_product to include category:
    def save_product(self):
        """Save product changes to server"""
        if not self.current_product:
            messagebox.showwarning("No Product", "Please select a product first")
            return
            
        # Collect edited values
        edited_data = {}
        for key, entry in self.field_entries.items():
            edited_data[key] = entry.get().strip()
        
        edited_data['ingredients'] = self.ingredients_text.get("1.0", tk.END).strip()
        edited_data['notes'] = self.notes_text.get("1.0", tk.END).strip()
        edited_data['product_id'] = self.current_product.get('id')
        edited_data['arabic_ingredients'] = self.arabic_ingredients_text.get("1.0", tk.END).strip()
        edited_data['arabic_notes'] = self.arabic_notes_text.get("1.0", tk.END).strip()
        
        # ADD CATEGORY ID
        category_selection = self.category_var.get()
        if category_selection != "-- No Category --":
            for cat in self.categories:
                display = f"{cat.get('name_ar', '')} - {cat.get('name_en', '')}"
                if display == category_selection:
                    edited_data['category_id'] = cat.get('id')
                    break
        else:
            edited_data['category_id'] = None
        
        self.status_label.config(text="Saving to server...")
        
        threading.Thread(target=self._save_bg, args=(edited_data,), daemon=True).start()

    def _save_bg(self, data):
        """Background save to server"""
        try:
            response = requests.post(f"{self.server_url}/api/update_product", json=data, timeout=30)
            result = response.json()
            
            if result.get('success'):
                self.after(0, lambda: self.status_label.config(text="Product saved successfully", foreground="green"))
            else:
                self.after(0, lambda: self.status_label.config(text=f"Save failed: {result.get('message')}", foreground="red"))
                
        except Exception as e:
            error_msg = f"Save error: {e}"
            self.after(0, lambda msg=error_msg: self.status_label.config(text=msg, foreground="red"))

    def delete_product(self):
        """Delete the selected product"""
        selection = self.product_tree.selection()
        if not selection:
            messagebox.showwarning("No Selection", "Please select a product to delete")
            return
            
        product_id = self.product_tree.item(selection[0])['values'][0]
        product_name = self.product_tree.item(selection[0])['values'][1]
        
        if not messagebox.askyesno("Confirm Delete", f"Are you sure you want to delete '{product_name}'?"):
            return
            
        try:
            response = requests.post(
                f"{self.server_url}/api/delete_product",
                json={"product_id": product_id}
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    self.status_label.config(text=f"Product '{product_name}' deleted successfully", foreground="green")
                    self.load_products()
                    # Clear right panel
                    for entry in self.field_entries.values():
                        entry.delete(0, tk.END)
                    self.ingredients_text.delete("1.0", tk.END)
                    self.notes_text.delete("1.0", tk.END)
                    self.image_canvas.delete("all")
                    self.current_product = None
                    self.product_images = []
                else:
                    self.status_label.config(text=f"Error: {data.get('message', 'Unknown error')}", foreground="red")
            else:
                self.status_label.config(text=f"Server error: {response.status_code}", foreground="red")
        except Exception as e:
            self.status_label.config(text=f"Error deleting product: {str(e)}", foreground="red")

    def add_image(self):
        """Add a new image to the current product"""
        if not self.current_product:
            messagebox.showwarning("No Product", "Please select a product first")
            return
            
        file_path = filedialog.askopenfilename(filetypes=[("Images","*.png;*.jpg;*.jpeg;*.bmp;*.tif")])
        if not file_path:
            return
            
        try:
            # Validate file exists and is readable
            if not os.path.exists(file_path):
                self.status_label.config(text="File not found", foreground="red")
                return
            
            # Check file size (max 10MB)
            file_size = os.path.getsize(file_path)
            if file_size > 10 * 1024 * 1024:
                self.status_label.config(text="File too large (max 10MB)", foreground="red")
                return
            
            # Validate image format
            try:
                test_img = Image.open(file_path)
                test_img.verify()
            except Exception as img_err:
                self.status_label.config(text=f"Invalid image file: {str(img_err)}", foreground="red")
                return
            
            with open(file_path, "rb") as f:
                image_data = f.read()
                
            if not image_data:
                self.status_label.config(text="Empty file", foreground="red")
                return
                
            response = requests.post(
                f"{self.server_url}/api/add_product_image",
                files={"file": ("image.jpg", image_data)},
                data={"product_id": self.current_product.get('id')},
                timeout=30
            )
            
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    self.status_label.config(text="Image added successfully", foreground="green")
                    # Reload product details to get updated images
                    self.load_product_details(self.current_product.get('id'))
                else:
                    self.status_label.config(text=f"Error: {data.get('message', 'Unknown error')}", foreground="red")
            else:
                self.status_label.config(text=f"Server error: {response.status_code}", foreground="red")
        except Exception as e:
            self.status_label.config(text=f"Error adding image: {str(e)}", foreground="red")

    def delete_image(self):
        """Delete the selected image"""
        if self.current_image_index < 0 or not self.product_images:
            messagebox.showwarning("No Image", "No image selected to delete")
            return
            
        if not messagebox.askyesno("Confirm Delete", "Are you sure you want to delete this image?"):
            return
            
        image_id = self.product_images[self.current_image_index].get('id')
        
        try:
            response = requests.post(
                f"{self.server_url}/api/delete_product_image",
                json={"image_id": image_id},
                timeout=30
            )
            
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    self.status_label.config(text="Image deleted successfully", foreground="green")
                    self.load_product_details(self.current_product.get('id'))
                else:
                    self.status_label.config(text=f"Error: {data.get('message', 'Unknown error')}", foreground="red")
            else:
                self.status_label.config(text=f"Server error: {response.status_code}", foreground="red")
        except Exception as e:
            self.status_label.config(text=f"Error deleting image: {str(e)}", foreground="red")

    def prev_image(self):
        """Show previous image"""
        if not self.product_images:
            return
            
        self.current_image_index = (self.current_image_index - 1) % len(self.product_images)
        self.display_image()
        self.image_label.config(text=f"Image {self.current_image_index + 1} of {len(self.product_images)}")

    def next_image(self):
        """Show next image"""
        if not self.product_images:
            return
            
        self.current_image_index = (self.current_image_index + 1) % len(self.product_images)
        self.display_image()
        self.image_label.config(text=f"Image {self.current_image_index + 1} of {len(self.product_images)}")

    def display_image(self):
        """Display the current image on the canvas"""
        if not self.product_images or self.current_image_index < 0 or self.current_image_index >= len(self.product_images):
            self.image_canvas.delete("all")
            self.status_label.config(text="No image to display")
            return
            
        image_data = self.product_images[self.current_image_index]
        image_id = image_data.get('id')
        
        if not image_id:
            self.status_label.config(text="Invalid image data", foreground="red")
            return
        
        try:
            # Get image data from server with proper error handling
            response = requests.get(f"{self.server_url}/api/get_image/{image_id}", timeout=10)
            if response.status_code == 200:
                try:
                    image_bytes = response.content
                    if not image_bytes:
                        self.status_label.config(text="Empty image data", foreground="red")
                        return
                    
                    image = Image.open(io.BytesIO(image_bytes))
                    # Display image
                    self._display_image_on_canvas(image)
                    self.status_label.config(text=f"Image {self.current_image_index + 1} of {len(self.product_images)}", foreground="black")
                except Exception as img_err:
                    self.status_label.config(text=f"Error processing image: {str(img_err)}", foreground="red")
            elif response.status_code == 404:
                self.status_label.config(text="Image not found on server", foreground="red")
            else:
                self.status_label.config(text=f"Error loading image: {response.status_code}", foreground="red")
        except requests.Timeout:
            self.status_label.config(text="Timeout loading image", foreground="red")
        except Exception as e:
            self.status_label.config(text=f"Error loading image: {str(e)}", foreground="red")

    def _display_image_on_canvas(self, image):
        """Display an image on the canvas with current zoom level"""
        try:
            # Validate image
            if image is None:
                self.image_canvas.delete("all")
                return
            
            # Convert image to RGB if necessary (handle PNG with transparency, etc.)
            if image.mode in ('RGBA', 'LA', 'P'):
                rgb_image = Image.new('RGB', image.size, (255, 255, 255))
                rgb_image.paste(image, mask=image.split()[-1] if image.mode == 'RGBA' else None)
                image = rgb_image
            
            # Calculate new size based on zoom level
            width, height = image.size
            if width == 0 or height == 0:
                self.image_canvas.delete("all")
                self.status_label.config(text="Invalid image dimensions", foreground="red")
                return
                
            new_width = int(width * self.zoom_level)
            new_height = int(height * self.zoom_level)
            
            # Ensure minimum size
            new_width = max(new_width, 50)
            new_height = max(new_height, 50)
            
            # Ensure canvas exists and is valid
            try:
                if not self.image_canvas.winfo_exists():
                    return
            except tk.TclError:
                return
            
            # Resize image using best available method
            try:
                resized_image = image.resize((new_width, new_height), Image.Resampling.LANCZOS)
            except AttributeError:
                # Fallback for older PIL versions
                resized_image = image.resize((new_width, new_height), Image.LANCZOS)
            except Exception as resize_err:
                self.status_label.config(text=f"Error resizing image: {str(resize_err)}", foreground="red")
                return
            
            # Convert to PhotoImage and keep a reference
            try:
                self.photo = ImageTk.PhotoImage(resized_image)
            except Exception as photo_err:
                self.status_label.config(text=f"Error converting image: {str(photo_err)}", foreground="red")
                return
            
            # Clear canvas and display image
            self.image_canvas.delete("all")
            self.canvas_image_id = self.image_canvas.create_image(0, 0, anchor=tk.NW, image=self.photo)
            
            # Update scroll region to encompass the image
            self.image_canvas.configure(scrollregion=(0, 0, new_width, new_height))
        except Exception as e:
            print(f"[ERROR] Error displaying image: {e}")
            import traceback
            traceback.print_exc()
            self.status_label.config(text=f"Error displaying image: {str(e)}", foreground="red")

    def zoom_in(self):
        """Zoom in the image"""
        if not self.product_images or self.current_image_index < 0:
            return
        
        self.zoom_level = min(self.zoom_level * 1.2, 5.0)  # Max 5x zoom
        self.display_image()

    def zoom_out(self):
        """Zoom out the image"""
        if not self.product_images or self.current_image_index < 0:
            return
        
        self.zoom_level = max(self.zoom_level / 1.2, 0.2)  # Min 0.2x zoom
        self.display_image()

    def reset_zoom(self):
        """Reset zoom to default"""
        if not self.product_images or self.current_image_index < 0:
            return
            
        self.zoom_level = 1.0
        self.display_image()

    def on_mouse_down(self, event):
        """Record mouse position for panning"""
        self.pan_start_x = event.x
        self.pan_start_y = event.y

    def on_mouse_drag(self, event):
        """Pan the image"""
        if not self.product_images or self.current_image_index < 0:
            return
        
        # Calculate drag delta
        dx = self.pan_start_x - event.x
        dy = self.pan_start_y - event.y
        
        # Scroll the canvas
        self.image_canvas.xview_scroll(int(dx), "units")
        self.image_canvas.yview_scroll(int(dy), "units")
        
        # Update start position
        self.pan_start_x = event.x
        self.pan_start_y = event.y

    def on_mousewheel(self, event):
        """Handle mouse wheel for zooming"""
        if not self.product_images:
            return
            
        # Windows/Mac: event.delta, Linux: event.num
        if event.delta:
            # Windows/Mac
            if event.delta > 0:
                self.zoom_in()
            else:
                self.zoom_out()
        else:
            # Linux
            if event.num == 4:
                self.zoom_in()
            else:
                self.zoom_out()
