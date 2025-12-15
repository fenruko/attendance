# qa_widget.py (Updated with Category Menu)
import tkinter as tk
from tkinter import ttk, messagebox
import requests
import threading
import arabic_reshaper
from bidi.algorithm import get_display
import io
from PIL import Image, ImageTk

def get_bidi_text(text):
    if not text: return ""
    try:
        reshaped_text = arabic_reshaper.reshape(text)
        return get_display(reshaped_text)
    except:
        return text

class ProductQAWidget(ttk.Frame):
    def __init__(self, parent, server_url=None):
        super().__init__(parent)
        self.server_url = server_url
        self.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        self.categories = []
        
        # Build the UI first
        self._build_ui()
        
        # Then load categories in the background
        if self.server_url:
            threading.Thread(target=self.load_categories, daemon=True).start()

    def _build_ui(self):
        # 1. Main Container: PanedWindow to split Sidebar and QA Area
        self.paned_main = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        self.paned_main.pack(fill=tk.BOTH, expand=True)

        # --- LEFT SIDEBAR: Categories ---
        self.sidebar = ttk.Frame(self.paned_main, width=220)
        self.paned_main.add(self.sidebar, weight=0)

        # Sidebar Title
        ttk.Label(self.sidebar, text="📂 Categories", font=("Arial", 12, "bold")).pack(pady=(10, 5), padx=5)
        
        # Sidebar List (Treeview)
        list_frame = ttk.Frame(self.sidebar)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.cat_tree = ttk.Treeview(list_frame, show="tree", selectmode="browse")
        
        cat_scroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.cat_tree.yview)
        self.cat_tree.configure(yscrollcommand=cat_scroll.set)
        
        self.cat_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        cat_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        # Bind click event
        self.cat_tree.bind("<<TreeviewSelect>>", self.on_category_select)

        # --- RIGHT AREA: Original QA Interface ---
        self.qa_frame = ttk.Frame(self.paned_main)
        self.paned_main.add(self.qa_frame, weight=4)

        # Create canvas + scrollbar for the QA area
        canvas = tk.Canvas(self.qa_frame)
        scrollbar = ttk.Scrollbar(self.qa_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)
        
        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        def on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        canvas.bind("<MouseWheel>", on_mousewheel)
        
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # --- ORIGINAL QA WIDGET CONTENTS (Parented to scrollable_frame) ---
        
        # Title
        title = ttk.Label(scrollable_frame, text="Ask About Products", font=("Arial", 14, "bold"))
        title.pack(pady=10)
        
        # Question input
        q_frame = ttk.LabelFrame(scrollable_frame, text="Your Question", padding=10)
        q_frame.pack(fill=tk.X, padx=10, pady=5)
        
        self.question_entry = tk.Text(q_frame, height=3, width=60, wrap=tk.WORD)
        self.question_entry.pack(fill=tk.X, expand=True)
        
        # Ask button
        btn_frame = ttk.Frame(scrollable_frame)
        btn_frame.pack(fill=tk.X, padx=10, pady=10)
        
        self.ask_btn = ttk.Button(btn_frame, text="Ask", command=self.ask_question)
        self.ask_btn.pack(side=tk.RIGHT)
        
        ttk.Button(btn_frame, text="Clear", command=self.clear_all).pack(side=tk.RIGHT, padx=5)
        
        # Answer display
        ans_frame = ttk.LabelFrame(scrollable_frame, text="Answer / Product Info", padding=10)
        ans_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        
        # Paned window for text and images
        self.paned = ttk.PanedWindow(ans_frame, orient=tk.HORIZONTAL)
        self.paned.pack(fill=tk.BOTH, expand=True)
        
        # Text frame
        text_frame = ttk.Frame(self.paned)
        self.paned.add(text_frame, weight=1)
        
        self.answer_text = tk.Text(text_frame, height=15, width=60, wrap=tk.WORD, state='disabled')
        self.answer_text.pack(fill=tk.BOTH, expand=True)
        
        # Images frame
        images_frame = ttk.Frame(self.paned)
        self.paned.add(images_frame, weight=1)
        
        # Image controls
        img_controls = ttk.Frame(images_frame)
        img_controls.pack(fill=tk.X)
        
        ttk.Button(img_controls, text="Previous", command=self.prev_image).pack(side=tk.LEFT, padx=5)
        self.image_label = ttk.Label(img_controls, text="No image selected")
        self.image_label.pack(side=tk.LEFT, expand=True)
        ttk.Button(img_controls, text="Next", command=self.next_image).pack(side=tk.LEFT, padx=5)
        
        # Zoom controls
        zoom_frame = ttk.Frame(images_frame)
        zoom_frame.pack(fill=tk.X)
        ttk.Button(zoom_frame, text="Zoom In", command=self.zoom_in).pack(side=tk.LEFT, padx=5)
        ttk.Button(zoom_frame, text="Zoom Out", command=self.zoom_out).pack(side=tk.LEFT, padx=5)
        ttk.Button(zoom_frame, text="Reset Zoom", command=self.reset_zoom).pack(side=tk.LEFT, padx=5)
        
        # Image canvas
        self.image_canvas = tk.Canvas(images_frame, bg='white')
        self.image_canvas.pack(fill=tk.BOTH, expand=True)
        
        # Scrollbars for canvas
        h_scrollbar = ttk.Scrollbar(images_frame, orient=tk.HORIZONTAL, command=self.image_canvas.xview)
        h_scrollbar.pack(side=tk.BOTTOM, fill=tk.X)
        v_scrollbar = ttk.Scrollbar(images_frame, orient=tk.VERTICAL, command=self.image_canvas.yview)
        v_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.image_canvas.configure(xscrollcommand=h_scrollbar.set, yscrollcommand=v_scrollbar.set)
        
        # Bind mouse events for panning
        self.image_canvas.bind("<ButtonPress-1>", self.on_mouse_down)
        self.image_canvas.bind("<B1-Motion>", self.on_mouse_drag)
        self.image_canvas.bind("<MouseWheel>", self.on_canvas_mousewheel)
        
        # Variables for zoom and pan
        self.zoom_level = 1.0
        self.pan_start_x = 0
        self.pan_start_y = 0
        self.product_images = []
        self.current_image_index = 0
        
        # Status label
        self.status_label = ttk.Label(scrollable_frame, text="", foreground="blue")
        self.status_label.pack(pady=5)

    def load_categories(self):
        """Fetch categories from the server"""
        if not self.server_url: return
        try:
            response = requests.get(f"{self.server_url}/api/get_categories", timeout=5)
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    self.categories = data.get('categories', [])
                    self.after(0, self._update_category_tree)
        except Exception as e:
            print(f"Error loading categories: {e}")

    def _update_category_tree(self):
        """Populate the sidebar with categories"""
        for item in self.cat_tree.get_children():
            self.cat_tree.delete(item)
            
        for cat in self.categories:
            name_en = cat.get('name_en', 'Unknown')
            name_ar = cat.get('name_ar', '')
            
            # Display format: Arabic (English)
            if name_ar:
                display_text = f"{name_ar} ({name_en})"
            else:
                display_text = name_en
                
            # Use BiDi text for correct Arabic rendering
            display_text = get_bidi_text(display_text)
            
            # Insert into tree, storing the category ID
            self.cat_tree.insert('', 'end', text=display_text, values=(cat.get('id'),))

    def on_category_select(self, event):
        """Handle category selection from sidebar"""
        selection = self.cat_tree.selection()
        if not selection: return
        
        category_id = self.cat_tree.item(selection[0])['values'][0]
        self.status_label.config(text="Loading products...", foreground="blue")
        
        # Fetch products in background
        threading.Thread(target=self._load_products_by_category_bg, args=(category_id,), daemon=True).start()

    def _load_products_by_category_bg(self, category_id):
        """Background fetch for products in a category"""
        try:
            response = requests.post(
                f"{self.server_url}/api/search_by_category", 
                json={'category_id': category_id}, 
                timeout=10
            )
            
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    products = data.get('products', [])
                    self.after(0, self._display_simplified_products, products)
                else:
                    self.after(0, lambda: self.status_label.config(text="Failed to load products", foreground="red"))
            else:
                self.after(0, lambda: self.status_label.config(text=f"Server error: {response.status_code}", foreground="red"))
        except Exception as e:
            self.after(0, lambda: self.status_label.config(text=f"Error: {e}", foreground="red"))

    def _display_simplified_products(self, products):
        """Display simplified product list in the answer text area"""
        self.answer_text.config(state='normal')
        self.answer_text.delete("1.0", tk.END)
        
        if not products:
            self.answer_text.insert("1.0", "No products found in this category.")
            self.answer_text.config(state='disabled')
            self.status_label.config(text="No products found", foreground="orange")
            self.image_canvas.delete("all")
            self.image_label.config(text="No products")
            return

        display_lines = []
        for p in products:
            # 1. Name & Brand
            name = p.get('name', 'Unknown')
            name_ar = p.get('arabic_name', '')
            brand = p.get('brand', 'Unknown')
            header = f"🔹 {name}"
            if name_ar: header += f" | {get_bidi_text(name_ar)}"
            header += f" ({brand})"
            
            # 2. Simplified Ingredients (First 100 chars)
            ingredients = p.get('ingredients', '') or p.get('arabic_ingredients', '')
            if ingredients:
                if len(ingredients) > 100:
                    ingredients = ingredients[:100] + "..."
                ing_line = f"   💊 Ingredients: {ingredients}"
            else:
                ing_line = "   💊 Ingredients: N/A"

            # 3. Simplified Notes
            notes = p.get('notes', '') or p.get('arabic_notes', '')
            if notes:
                if len(notes) > 100:
                    notes = notes[:100] + "..."
                note_line = f"   📝 Notes: {notes}"
            else:
                note_line = ""

            display_lines.append(header)
            display_lines.append(ing_line)
            if note_line: display_lines.append(note_line)
            display_lines.append("_" * 50 + "\n") # Separator

        full_text = "\n".join(display_lines)
        self.answer_text.insert("1.0", full_text)
        self.answer_text.config(state='disabled')
        
        self.status_label.config(text=f"Loaded {len(products)} products from category", foreground="green")
        
        # Load images for the first product automatically
        if products:
            self._load_product_images(products[0])

    def ask_question(self):
        question = self.question_entry.get("1.0", tk.END).strip()
        if not question:
            messagebox.showwarning("Empty Question", "Please enter a question first.")
            return
        
        self.status_label.config(text="Searching...", foreground="blue")
        self.ask_btn.config(state='disabled')
        
        # Run in background thread
        threading.Thread(target=self._ask_bg, args=(question,), daemon=True).start()

    def _ask_bg(self, question):
        try:
            response = requests.post(
                f"{self.server_url}/api/qa",
                json={"question": question},
                timeout=10
            )
            
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    answer = data.get('answer', 'No answer found.')
                    products = data.get('products', [])
                    self._display_answer(answer, products, success=True)
                else:
                    self._display_answer(f"Error: {data.get('message', 'Unknown error')}", [], success=False)
            else:
                self._display_answer(f"Server error: {response.status_code}", [], success=False)
                
        except Exception as e:
            self._display_answer(f"Connection error: {str(e)}", [], success=False)

    def _display_answer(self, text, products, success=True):
        # Update UI from background thread safely
        self.after(0, self._update_answer_ui, text, products, success)

    def _update_answer_ui(self, text, products, success):
        self.answer_text.config(state='normal')
        self.answer_text.delete("1.0", tk.END)
        lines = text.split('\n')
        reshaped_lines = [get_bidi_text(line) for line in lines]
        display_text = '\n'.join(reshaped_lines)
        self.answer_text.insert("1.0", display_text)
        self.answer_text.config(state='disabled')
        
        # Clear previous product images
        self.product_images = []
        
        # If multiple products, show selector
        if len(products) > 1:
            self._show_product_selector(products)
        elif len(products) == 1:
            self._load_product_images(products[0])
        else:
            self.image_canvas.delete("all")
            self.image_label.config(text="No images")
        
        if success:
            self.status_label.config(text="Answer received", foreground="green")
        else:
            self.status_label.config(text="Error occurred", foreground="red")
        
        self.ask_btn.config(state='normal')

    def _load_product_images(self, product_data):
        """
        Loads the list of image data dictionaries for a single product.
        """
        product_id = product_data.get('id')
        
        # If the product data already contains the image list, use it directly
        if product_data.get('images'):
            self.product_images = product_data['images']
        else:
            # Fetch the images from the server
            try:
                response = requests.get(
                    f"{self.server_url}/api/get_product_images/{product_id}",
                    timeout=10
                )
                if response.status_code == 200:
                    data = response.json()
                    if data.get('success'):
                        self.product_images = data.get('images', [])
                    else:
                        self.product_images = []
                else:
                    self.product_images = []
            except Exception as e:
                self.product_images = []

        self.current_product_id = product_id
        
        if self.product_images:
            # Set the first image as current and display it
            self.current_image_index = 0
            self.display_image()
        else:
            # Clear the display if no images are found
            self.image_canvas.delete("all")
            self.image_label.config(text="No images available for this product.")
            self.current_image_index = -1 
            self.product_images = []

    def prev_image(self):
        if self.product_images:
            self.current_image_index = (self.current_image_index - 1) % len(self.product_images)
            self.display_image()
            self._update_image_label()

    def next_image(self):
        if self.product_images:
            self.current_image_index = (self.current_image_index + 1) % len(self.product_images)
            self.display_image()
            self._update_image_label()

    def _update_image_label(self):
        if self.product_images:
            label_text = f"Image {self.current_image_index + 1} of {len(self.product_images)}"
        else:
            label_text = "No image selected"
        self.image_label.config(text=label_text)

    def clear_all(self):
        self.question_entry.delete("1.0", tk.END)
        self.answer_text.config(state='normal')
        self.answer_text.delete("1.0", tk.END)
        self.answer_text.config(state='disabled')
        self.image_canvas.delete("all")
        self.product_images = []
        self.status_label.config(text="")

    def _show_product_selector(self, products):
        """Display a list of products for user to select from."""
        if hasattr(self, 'selector_frame'):
            self.selector_frame.destroy()
        
        self.selector_frame = ttk.Frame(self.paned)
        self.paned.add(self.selector_frame, weight=1)
        
        ttk.Label(self.selector_frame, text="Select a Product:").pack(pady=5)
        
        self.product_listbox = tk.Listbox(self.selector_frame)
        self.product_listbox.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        for product in products:
            display_name = f"{product.get('name', 'Unknown')} ({product.get('brand', 'Unknown')})"
            self.product_listbox.insert(tk.END, display_name)
        
        self.product_listbox.bind('<<ListboxSelect>>', self._on_product_select_from_list)
        self.selector_products = products

    def _on_product_select_from_list(self, event):
        selection = self.product_listbox.curselection()
        if not selection: return
            
        index = selection[0]
        selected_product = self.selector_products[index]
        self._load_product_images(selected_product)
        self.image_label.config(text=f"Images for: {selected_product.get('name', 'Unknown')}")

    def display_image(self):
        if self.current_image_index < 0 or not self.product_images: return
            
        image_data = self.product_images[self.current_image_index]
        
        try:
            response = requests.get(f"{self.server_url}/api/get_image/{image_data.get('id')}")
            if response.status_code == 200:
                image_bytes = response.content
                image = Image.open(io.BytesIO(image_bytes))
                self._display_image_on_canvas(image)
        except Exception as e:
            self.status_label.config(text=f"Error loading image: {str(e)}", foreground="red")

    def _display_image_on_canvas(self, image):
        width, height = image.size
        new_width = int(width * self.zoom_level)
        new_height = int(height * self.zoom_level)
        
        resized_image = image.resize((new_width, new_height), Image.LANCZOS)
        self.photo = ImageTk.PhotoImage(resized_image)
        
        self.image_canvas.delete("all")
        self.image_canvas.create_image(0, 0, anchor=tk.NW, image=self.photo)
        self.image_canvas.configure(scrollregion=self.image_canvas.bbox("all"))

    def zoom_in(self):
        if not self.product_images: return
        self.zoom_level *= 1.2
        self.display_image()

    def zoom_out(self):
        if not self.product_images: return
        self.zoom_level /= 1.2
        self.display_image()

    def reset_zoom(self):
        if not self.product_images: return
        self.zoom_level = 1.0
        self.display_image()

    def on_mouse_down(self, event):
        self.pan_start_x = event.x
        self.pan_start_y = event.y

    def on_mouse_drag(self, event):
        if not self.product_images: return
        dx = event.x - self.pan_start_x
        dy = event.y - self.pan_start_y
        self.image_canvas.scan_dragto(dx, dy, gain=1)

    def on_canvas_mousewheel(self, event):
        if self.current_image_index < 0: return
        if event.delta:
            if event.delta > 0: self.zoom_in()
            else: self.zoom_out()
        else:
            if event.num == 4: self.zoom_in()
            else: self.zoom_out()