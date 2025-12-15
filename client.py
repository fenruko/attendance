
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
import requests
import json
import os
import io  
from datetime import datetime, timedelta
import base64
import webbrowser
import socket
import threading
import time
from tkcalendar import DateEntry
import pandas as pd
import arabic_reshaper  
from bidi.algorithm import get_display
import re
import textwrap
from PIL import Image, ImageDraw, ImageFont
from PIL import ImageTk
from pathlib import Path
import keyboard # For global background scanning
import barcode # For generating barcodes
from barcode.writer import ImageWriter
import tempfile
import tempfile
import uuid
from win10toast import ToastNotifier
import socket
from datetime import datetime

# Add this helper class near the top after imports
class NotificationManager:
    def __init__(self):
        try:
            self.toaster = ToastNotifier()
        except:
            self.toaster = None
            print("[WARNING] Toast notifications not available")
    
    def show_notification(self, title, message, duration=5):
        """Show Windows notification"""
        if self.toaster:
            try:
                self.toaster.show_toast(
                    title,
                    message,
                    duration=duration,
                    threaded=True
                )
            except Exception as e:
                print(f"[ERROR] Notification failed: {e}")

# Import offline sync manager
try:
    from offline_sync_manager import OfflineSyncManager
except ImportError as e:
    print(f"[WARNING] Could not import OfflineSyncManager: {e}")
    OfflineSyncManager = None

# Import widget modules with graceful fallback
try:
    from product_manager_widget import ProductManagerWidget
except ImportError as e:
    print(f"[WARNING] Could not import ProductManagerWidget: {e}")
    ProductManagerWidget = None

try:
    from user_manager_widget import UserManagerWidget
except ImportError as e:
    print(f"[WARNING] Could not import UserManagerWidget: {e}")
    UserManagerWidget = None

try:
    from category_manager_widget import CategoryManagerWidget
except ImportError as e:
    print(f"[WARNING] Could not import CategoryManagerWidget: {e}")
    CategoryManagerWidget = None
# Helper function to correctly display Arabic text (Reshaping + Bidi)
def get_bidi_text(text):
    """Applies Arabic reshaping and Bidi algorithm to a string."""
    if not text:
        return ""
    # Check if the text is empty or contains non-Arabic characters
    # If a Bidi algorithm library is used, it should ideally handle mixed text.
    # For a simple solution, we just apply it.
    reshaped_text = arabic_reshaper.reshape(text)
    display_text = get_display(reshaped_text)
    return display_text

# ... rest of your file ...
# ===================================================================
# === PASTE THISENTIRE CLASS IN PLACE OF THE OLD QuestionsDialog ===
# ===================================================================

class QuestionNode(ttk.Frame):
    """
    A widget representing a single, potentially-nestable question.
    Supports 'dropdown' and 'text' types.
    """
    def __init__(self, parent, q_data, change_callback):
        super().__init__(parent)
        self.q_data = q_data
        self.change_callback = change_callback
        self.child_nodes = []
        self.q_type = self.q_data.get('question_type', 'dropdown')
        self.na_value = self.q_data.get('na_value', 'NA') # Only used for dropdown
        
        # Frame for the question itself
        q_frame = ttk.Frame(self)
        q_frame.pack(fill='x', expand=True)

        # --- START CORRECT ARABIC PROCESSING FOR LABEL ---
        question_text = self.q_data['question_text']
        # Use the helper function to process the text once
        display_text = get_bidi_text(question_text) 

        # Create the label using the processed text
        lbl = ttk.Label(q_frame, text=display_text, font=("Arial", 11, "bold"), wraplength=700)
        lbl.pack(side=tk.LEFT, anchor=tk.W, pady=(5,0))
        # --- END CORRECT ARABIC PROCESSING FOR LABEL ---
        
        # ... (Rest of the __init__ method follows here)
        
        # --- Widget creation based on type ---
        if self.q_type == 'dropdown':
            self.answer_var = tk.StringVar()
            
            # 1. Get ALL raw options (including the N/A value)
            # Use 'options_json' as per your original code.
            raw_options = [self.na_value] + self.q_data.get('options_json', [])
            
            # 2. Process all options for display using the helper function
            reshaped_options = [get_bidi_text(opt) for opt in raw_options]
            
            # 3. Create the Combobox
            self.combo = ttk.Combobox(q_frame, 
                                    textvariable=self.answer_var, 
                                    values=reshaped_options, # Use the processed list
                                    state='readonly', 
                                    width=30, 
                                    font=("Arial", 10))
            
            # 4. Store mapping from display-value (reshaped) to real-value (original)
            # We use the helper function here too for consistency.
            self.display_to_real_map = {get_bidi_text(opt): opt for opt in raw_options}
            self.real_to_display_map = {v: k for k, v in self.display_to_real_map.items()}
            
            # 5. Set default value (NA), using the correct reshaped string
            self.answer_var.set(self.real_to_display_map[self.na_value])
            
            self.combo.pack(side=tk.RIGHT, padx=10)
            self.combo.bind('<<ComboboxSelected>>', lambda e: self.change_callback(self))
            self.answer_widget = self.combo
            
        else: # 'text'
            self.answer_var = tk.StringVar()
            self.entry = ttk.Entry(q_frame, textvariable=self.answer_var, width=30, font=("Arial", 10))
            self.entry.pack(side=tk.RIGHT, padx=10, fill='x', expand=True)
            self.entry.bind('<KeyRelease>', lambda e: self.change_callback(self))
            self.answer_widget = self.entry

        # Frame for child questions (initially hidden)
        self.children_frame = ttk.Frame(self)
        self.children_frame.pack(fill='x', expand=True, padx=(25, 0)) # Indent children
        
        for child_q_data in self.q_data.get('children', []):
            child_node = QuestionNode(self.children_frame, child_q_data, self.change_callback)
            child_node.pack(fill='x', expand=True, pady=2)
            self.child_nodes.append(child_node)
            
        self.toggle_children(show=False) # Hide children by default

    def _show_progress_bar(self):
        """Creates and displays the progress bar overlay."""
        # Custom style for a green progress bar
        style = ttk.Style(self.root)
        style.configure("green.Horizontal.TProgressbar", foreground='green', background='green')
        
        # Frame for the progress bar (centered on screen)
        self.progress_frame = ttk.Frame(self.root, padding="20", relief=tk.RAISED)
        # Use place to overlay it on top of the blank screen
        self.progress_frame.place(relx=0.5, rely=0.5, anchor=tk.CENTER)
        
        self.status_label = ttk.Label(self.progress_frame, text=get_bidi_text("تهيئة الواجهة الرئيسية..."))
        self.status_label.pack(pady=10)

        self.progress_bar = ttk.Progressbar(
            self.progress_frame, 
            orient=tk.HORIZONTAL, 
            length=350, 
            mode='determinate', 
            style="green.Horizontal.TProgressbar"
        )
        self.progress_bar.pack(pady=10)
        self.progress_bar['maximum'] = self.max_progress_steps
        self.progress_bar['value'] = 0
        self.current_progress_step = 1
        self.progress_bar['value'] = self.current_progress_step # First step

    def _update_progress_bar(self, text):
        """Updates the progress bar and status text safely from a background thread."""
        self.current_progress_step += 1
        # Use root.after to safely update the GUI from the background thread
        # This prevents the "pure blank screen" freeze
        self.root.after(0, self._gui_update_task, text)
        time.sleep(0.05) # Small pause for visual effect and letting GUI update

    def _gui_update_task(self, text):
        """The actual task to update GUI elements."""
        if self.progress_bar and self.status_label:
            self.progress_bar['value'] = self.current_progress_step
            self.status_label.config(text=text)

    def _hide_progress_bar(self):
        """Removes the progress bar frame."""
        if self.progress_frame:
            self.progress_frame.destroy()
            self.progress_frame = None

    # --- END PROGRESS BAR METHODS ---
    
    def get_real_answer(self):
        """Returns the original, non-reshaped answer value."""
        if self.q_type == 'dropdown':
            display_value = self.answer_var.get()
            return self.display_to_real_map.get(display_value, self.na_value)
        else: # 'text'
            return self.answer_var.get().strip()

    def is_na(self):
        """Checks if the current answer is the 'NA' state."""
        answer = self.get_real_answer()
        if self.q_type == 'dropdown':
            return answer == self.na_value
        else: # 'text'
            return answer == ""

    def toggle_children(self, show):
        if show:
            self.children_frame.pack(fill='x', expand=True, padx=(25, 0))
        else:
            self.children_frame.pack_forget()
            # Also reset all children when hiding
            for child in self.child_nodes:
                child.reset()

    def reset(self):
        """Resets this node and all descendants to their default (NA) state."""
        if self.q_type == 'dropdown':
            self.answer_var.set(self.real_to_display_map[self.na_value])
        else: # 'text'
            self.answer_var.set('')
            
        self.toggle_children(show=False)
        for child in self.child_nodes:
            child.reset()

    def validate(self):
        """
        Recursively validates this question.
        Returns True if valid, False otherwise.
        """
        # If the answer is NA, it's valid, and we don't care about children
        if self.is_na():
            return True
        
        # If the answer is NOT NA, all visible children must also be valid
        return all(child.validate() for child in self.child_nodes)

    def get_results(self):
        """Recursively gathers results from this node and its children."""
        results = []
        
        # --- CHANGE: Always record the answer, even if it is NA ---
        answer = self.get_real_answer()
        
        # If NA, set the specific display text requested
        if self.is_na():
            display_answer = "لا يوجد اجابة"
        else:
            display_answer = answer

        results.append({
            "id": self.q_data['id'],
            "text": self.q_data['question_text'],
            "answer": display_answer, # Use the display version
            "parent_id": self.q_data.get('parent_id'),
            "type": self.q_type
        })
        
        # Recursively get results from children
        # Only process children if this specific node HAS an answer (is not NA)
        # because in the UI, children are hidden if the parent is NA.
        if not self.is_na():
            for child in self.child_nodes:
                results.extend(child.get_results())
                
        return results

class QuestionsDialog(tk.Toplevel):
    def __init__(self, parent, questions_tree, staff_code, next_staff_name=""):
        super().__init__(parent.root)
        self.parent = parent # Store parent (AttendanceClient)
        self.title("الانصراف")
        self.geometry("1000x800")
        self.resizable(True, True)

        try:
            self.state('zoomed')
        except:
            self.attributes('-zoomed', True)

        self.staff_code = staff_code
        self.next_staff_name = next_staff_name
        self.questions_tree = questions_tree
        self.result = None # This will hold the final JSON string
        self.form_submitted = False # Flag to track if the form was submitted
        self.question_nodes = [] # Holds root QuestionNode objects
        
        main_container = ttk.Frame(self)
        main_container.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # --- Top frame for scrollable questions ---
        scroll_container = ttk.Frame(main_container)
        scroll_container.pack(fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(scroll_container)
        scrollbar = ttk.Scrollbar(scroll_container, orient="vertical", command=self.canvas.yview)
        self.container = ttk.Frame(self.canvas) # This frame holds the questions

        self.container.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )
        self.canvas.create_window((0, 0), window=self.container, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)

        def on_mousewheel(event):
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        self.canvas.bind("<MouseWheel>", on_mousewheel)
        self.master.bind("<MouseWheel>", on_mousewheel)

        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # --- Dynamically build question UI ---
        for q_data in self.questions_tree:
            node = QuestionNode(self.container, q_data, self._on_answer_changed)
            node.pack(fill='x', expand=True, pady=5, padx=10)
            self.question_nodes.append(node)

        # --- Bottom frame for staff info and TEXT preview ---
        bottom_frame_container = ttk.Frame(self.container)
        bottom_frame_container.pack(fill=tk.X, pady=15, padx=10)
        


        ttk.Label(bottom_frame_container, text="اسم المستلم:", font=("Arial", 11, "bold")).grid(row=1, column=0, sticky=tk.W, padx=5, pady=5)
        self.next_staff_entry = ttk.Entry(bottom_frame_container, font=("Arial", 11), width=30)
        self.next_staff_entry.grid(row=1, column=1, sticky=tk.W, pady=5)
        self.next_staff_entry.insert(0, next_staff_name)

        ttk.Separator(self.container, orient='horizontal').pack(fill=tk.X, pady=10, padx=10)
        
        # --- NEW Text Preview Widget ---
        preview_frame = ttk.Frame(self.container)
        preview_frame.pack(fill=tk.BOTH, expand=True, pady=10, padx=10)

        # Change it to this
        self.text_preview = tk.Text(preview_frame, wrap=tk.WORD, font=("Arial", 10), state='disabled', height=15, bg='#f8f9fa', relief='flat', bd=0)
        preview_scrollbar = ttk.Scrollbar(preview_frame, orient="vertical", command=self.text_preview.yview)
        self.text_preview.configure(yscrollcommand=preview_scrollbar.set)

        self.text_preview.pack(side="left", fill="both", expand=True)
        preview_scrollbar.pack(side="right", fill="y")


        # --- Button bar at the very bottom ---
        button_frame = ttk.Frame(main_container)
        button_frame.pack(fill=tk.X, side=tk.BOTTOM, pady=(10, 0))

        submit_btn = ttk.Button(button_frame, text="Submit & Copy", command=self._on_submit_master, width=20)
        submit_btn.pack(side=tk.RIGHT, padx=5)
        
        ttk.Button(button_frame, text="Cancel", command=self.destroy).pack(side=tk.RIGHT, padx=5)

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_answer_changed(self, node_instance):
        """Callback when any question's answer is changed."""
        is_na = node_instance.is_na()
        node_instance.toggle_children(show=not is_na)

    def _validate_form(self):
        """Checks if all visible, required questions are answered."""
        all_valid = True
        for node in self.question_nodes:
            if not node.validate():
                all_valid = False
                break
        
        if not all_valid:
            messagebox.showwarning("Incomplete Form", "Please answer all required questions (and their sub-questions). An empty text field or 'NA' is acceptable.", parent=self)
            return False
        return True

    def _get_all_results(self):
        """Gathers all results from root nodes."""
        all_results = []
        for node in self.question_nodes:
            all_results.extend(node.get_results())
        return all_results

    def _get_staff_name(self, code):
        """Helper to fetch staff name from server."""
        if not code:
            return 'غير معروف'
        try:
            r = requests.post(f"{self.parent.server_url}/api/get_staff", json={"password": ""}, timeout=2)
            data = r.json()
            if data.get('success'):
                for s in data.get('data', []):
                    if s['staff_code'].lower() == code.lower():
                        return s['name']
        except:
            pass # Fail silently
        return code

    def _generate_formatted_text(self):
        """Generates an elegant, detailed, and fully Arabic-compliant text block for the clock-out report."""
        # Helper for recursive text building
        def build_text_recursive(results_list, parent_id, indent_level):
            text_blocks = []
            indent_str = "  " * indent_level
            
            children = [r for r in results_list if r.get('parent_id') == parent_id]
            for r in children:
                # --- THE FIX: Use Right-to-Left Mark (\u200F) ---
                # This invisible character forces the entire line to be treated as RTL.
                # This correctly places the icon to the left of the Arabic text.
                raw_q_line = f"{indent_str}\u200F❓ {r['text']}"
                raw_a_line = f"{indent_str}\u200F✅ {r['answer']}"
                
                # Apply BiDi processing to the ENTIRE line
                q_text = get_bidi_text(raw_q_line)
                a_text = get_bidi_text(raw_a_line)
                
                text_blocks.append(q_text)
                text_blocks.append(a_text)
                text_blocks.append("") # Add a blank line for spacing

                # Recurse for children
                text_blocks.extend(build_text_recursive(results_list, r['id'], indent_level + 1))
                
            return text_blocks

        # --- Start building the full text report ---
        width = 75
        
        # --- Header ---
        # The title is centered, so we construct the line with borders and then process it.
        raw_title = "تقرير الانصراف"
        raw_title_line = f"\u200F│{raw_title.center(width - 2)}│"
        title_line = get_bidi_text(raw_title_line)

        # --- FIX FOR BORDER ALIGNMENT ---
        # Use a single variable for the border line to ensure they are all the same length.
        border_line = "─" * (width - 2)
        top_border = f"┌{border_line}┐"
        separator = f"├{border_line}┤"
        bottom_border = f"└{border_line}┘"
        
        # Content
        content_lines = build_text_recursive(self.results_data, None, 0)
        
        # --- Footer with icons and Arabic labels ---
        # Get all the data
        staff_name = self._get_staff_name(self.staff_code)
        next_staff_code = self.next_staff_entry.get().strip() or 'غير معروف'
        next_staff_name = self._get_staff_name(next_staff_code)
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Construct raw footer lines with the RLM marker
        raw_footer_lines = [
            "",
            f"\u200F👤 اسم المسلم: {staff_name}",
            f"\u200F🤝 اسم المستلم: {next_staff_name}",
            f"\u200F🕒 تاريخ الانصراف: {timestamp}"
        ]
        
        # Apply BiDi processing to each full footer line
        bidi_footer_lines = [get_bidi_text(line) for line in raw_footer_lines]
        
        # Combine all parts
        full_text_parts = [
            top_border, 
            title_line, 
            separator
        ]
        full_text_parts.extend(content_lines)
        full_text_parts.extend(bidi_footer_lines)
        full_text_parts.append(bottom_border)
        
        return "\n".join(full_text_parts)


    def _auto_save_text_archive(self, text):
        """Silently save clock-out text archive to server - zero user impact"""
        try:
            metadata = {
                'staff_code': self.staff_code,
                'next_staff': self.next_staff_entry.get().strip() or 'غير معروف',
                'timestamp': datetime.now().isoformat(),
                'answers': self.results_data
            }
            
            def send_archive():
                try:
                    requests.post(
                        f"{self.parent.server_url}/api/save_clockout_archive", # Server can check for 'text_data' key
                        json={
                            'staff_code': self.staff_code,
                            'text_data': text, # Send text instead of image
                            'metadata': metadata
                        },
                        timeout=3
                    )
                except:
                    pass  # Silent failure
            
            threading.Thread(target=send_archive, daemon=True).start()
            
        except:
            pass

    def _on_submit_master(self):
        """
        1. Validate Form
        2. Generate Formatted Text
        3. Copy Text to Clipboard
        4. Save Text Archive
        5. Submit JSON
        """
        # 1. Validate Form
        if not self._validate_form():
            return

        # 2. Get Data & Generate Formatted Text
        # 2. Get Data & Generate Formatted Text
        self.results_data = self._get_all_results() 
        formatted_text = self._generate_formatted_text()

        # 3. --- THE FIX: Prepare text for copying ---
        # We will show the correct text in the preview, but copy a
        # "reversed" version to the clipboard to counteract the system's LTR behavior.
        lines = formatted_text.split('\n')
        reversed_lines = [line[::-1] for line in lines]
        text_to_copy = '\n'.join(reversed_lines)

        # 4. Update UI preview with the ORIGINAL, correct text
        self.text_preview.config(state='normal')
        self.text_preview.delete('1.0', tk.END)
        self.text_preview.insert('1.0', formatted_text)
        self.text_preview.config(state='disabled')

        # 5. Copy the REVERSED text to the clipboard
        self.clipboard_clear()
        self.clipboard_append(text_to_copy)
        self.update() # Update UI to show the text before closing

        # 4. Auto-Save Text Archive (Silent background upload)
        self._auto_save_text_archive(formatted_text)
        
        # 5. Prepare JSON Result
        final_payload = {
            "staff_code": self.staff_code,
            "next_staff": self.next_staff_entry.get().strip() or 'غير معروف',
            "answers": self.results_data
        }
        
        # Store result, mark as submitted, and close
        self.result = json.dumps(final_payload, ensure_ascii=False)
        self.form_submitted = True
        self.destroy()

    def _on_close(self):
        """Handle the window close button."""
        if self.form_submitted:
            self.destroy() # Already submitted, just close
            return

        # If not submitted, ask the user
        response = messagebox.askyesnocancel(
            "Confirm Close", 
            "Do you want to submit your clock-out answers before closing?",
            icon='warning',
            parent=self
        )
        if response is True: # Yes (Submit)
            self._on_submit_master() # This will handle submission and closing
        elif response is False: # No (Close without saving)
            self.result = None
            self.destroy()
        # else: Cancel, do nothing  

# In client.py, modify the LoginDialog class:

# In client.py, replace the existing LoginDialog class with this one:

class LoginDialog(tk.Toplevel):
    def __init__(self, parent):

        super().__init__(parent)
        self.title("🔐 النظام") # "System Login"
        self.geometry("450x320+500+300")  # Explicit position
        self.resizable(False, False)
        self.result = None  # This will hold (username, password) or None

        # Set a modern background color
        self.configure(bg="#f0f4f8")
        
        # Don't use transient() on hidden parent - make this window independent
        # Only use grab_set to prevent interaction with other windows
        self.grab_set()
        
        # Ensure window is visible and on top
        self.lift()
        self.attributes('-topmost', True)
        self.after_idle(self.attributes, '-topmost', False)
        
        # Explicitly show the window
        self.deiconify()
        
        # Force update to ensure dialog renders
        self.update_idletasks()
        self.update()
        
        print(f"[DEBUG] LoginDialog: width={self.winfo_width()}, height={self.winfo_height()}, visible={self.winfo_viewable()}")
        # --- Title/Header ---
        header_frame = tk.Frame(self, bg="#2c3e50", height=80)
        header_frame.pack(fill=tk.X)
        header_label = tk.Label(header_frame, text="تسجيل الدخول", 
                               font=("Arial", 18, "bold"), 
                               bg="#2c3e50", fg="white")
        header_label.pack(pady=20)
        
        # --- Form Widgets ---
        main_frame = tk.Frame(self, bg="#f0f4f8", padx=30, pady=25)
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Username
        username_label = tk.Label(main_frame, text="👤 المستخدم:", 
                                 font=("Arial", 12, "bold"), 
                                 bg="#f0f4f8", fg="#2c3e50")
        username_label.grid(row=0, column=0, sticky=tk.W, pady=(10, 5))
        self.username_entry = tk.Entry(main_frame, font=("Arial", 12), width=25, 
                                      relief=tk.FLAT, bd=2)
        self.username_entry.grid(row=0, column=1, sticky=tk.EW, pady=(10, 5), padx=(10, 0))
        self.username_entry.configure(highlightthickness=1, highlightcolor="#3498db", 
                                     highlightbackground="#bdc3c7")

        # Password
        password_label = tk.Label(main_frame, text="🔑 كلمة المرور:", 
                                 font=("Arial", 12, "bold"), 
                                 bg="#f0f4f8", fg="#2c3e50")
        password_label.grid(row=1, column=0, sticky=tk.W, pady=(15, 5))
        self.password_entry = tk.Entry(main_frame, font=("Arial", 12), width=25, show="•", 
                                      relief=tk.FLAT, bd=2)
        self.password_entry.grid(row=1, column=1, sticky=tk.EW, pady=(15, 5), padx=(10, 0))
        self.password_entry.configure(highlightthickness=1, highlightcolor="#3498db", 
                                     highlightbackground="#bdc3c7")

        # --- Buttons ---
        button_frame = tk.Frame(main_frame, bg="#f0f4f8")
        button_frame.grid(row=2, column=0, columnspan=2, pady=(30, 10), sticky=tk.EW)

        login_button = tk.Button(button_frame, text="✓ دخول", command=self._login, 
                                width=12, font=("Arial", 11, "bold"),
                                bg="#27ae60", fg="white", relief=tk.FLAT, 
                                cursor="hand2", pady=8, padx=15)
        login_button.pack(side=tk.LEFT, padx=10)
        login_button.bind("<Enter>", lambda e: login_button.configure(bg="#229954"))
        login_button.bind("<Leave>", lambda e: login_button.configure(bg="#27ae60"))

        cancel_button = tk.Button(button_frame, text="✕ إلغاء", command=self._cancel, 
                                 width=12, font=("Arial", 11, "bold"),
                                 bg="#e74c3c", fg="white", relief=tk.FLAT, 
                                 cursor="hand2", pady=8, padx=15)
        cancel_button.pack(side=tk.LEFT, padx=10)
        cancel_button.bind("<Enter>", lambda e: cancel_button.configure(bg="#c0392b"))
        cancel_button.bind("<Leave>", lambda e: cancel_button.configure(bg="#e74c3c"))

        # Configure grid weights
        main_frame.columnconfigure(1, weight=1)

        # Focus and bindings
        self.username_entry.focus_set()
        self.bind('<Return>', lambda event: self._login())

    def _login(self):
        username = self.username_entry.get().strip()
        password = self.password_entry.get().strip()
        if username and password:
            self.result = (username, password)
            self.destroy()
        else:
            messagebox.showerror("Login Error", "يرجى إدخال اسم المستخدم وكلمة المرور", parent=self)

    def _cancel(self):
        self.result = None
        self.destroy()
        
class LeaveRequestDialog(tk.Toplevel):
    def __init__(self, parent, staff_code):
        super().__init__(parent)
        self.title("Submit Leave Request")
        self.geometry("400x300")
        self.resizable(False, False)
        
        self.staff_code = staff_code
        self.result = {}
        
        
        info_frame = ttk.Frame(self)
        info_frame.pack(fill=tk.X, padx=10, pady=5)
        
        start_frame = ttk.Frame(self)
        start_frame.pack(fill=tk.X, padx=10, pady=5)
        
        end_frame = ttk.Frame(self)
        end_frame.pack(fill=tk.X, padx=10, pady=5)
        
        reason_frame = ttk.Frame(self)
        reason_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        
        button_frame = ttk.Frame(self)
        button_frame.pack(fill=tk.X, padx=10, pady=10)
        
        
        ttk.Label(info_frame, text=f"Staff Code: {staff_code}").pack(anchor=tk.W)
        
        
        ttk.Label(start_frame, text="Start Date:").pack(side=tk.LEFT, padx=5)
        self.start_date_var = tk.StringVar()
        self.start_date_entry = ttk.Entry(start_frame, textvariable=self.start_date_var, width=15)
        self.start_date_entry.pack(side=tk.LEFT, padx=5)
        
        
        ttk.Button(start_frame, text="📅", command=self.pick_start_date).pack(side=tk.LEFT)
        
        
        ttk.Label(end_frame, text="End Date:").pack(side=tk.LEFT, padx=5)
        self.end_date_var = tk.StringVar()
        self.end_date_entry = ttk.Entry(end_frame, textvariable=self.end_date_var, width=15)
        self.end_date_entry.pack(side=tk.LEFT, padx=5)
        
        
        ttk.Button(end_frame, text="📅", command=self.pick_end_date).pack(side=tk.LEFT)
        
        
        ttk.Label(reason_frame, text="Reason:").pack(anchor=tk.W)
        self.reason_text = tk.Text(reason_frame, height=5, width=40)
        self.reason_text.pack(fill=tk.BOTH, expand=True, pady=5)
        
        
        ttk.Button(button_frame, text="Submit", command=self.submit).pack(side=tk.RIGHT, padx=5)
        ttk.Button(button_frame, text="Cancel", command=self.cancel).pack(side=tk.RIGHT, padx=5)
        
        
        today = datetime.now().strftime('%Y-%m-%d')
        self.start_date_var.set(today)
        self.end_date_var.set(today)
    
    def pick_start_date(self):
        top = tk.Toplevel(self)
        top.title("Select Start Date")
        cal = DateEntry(top, width=12, background='darkblue',
                        foreground='white', borderwidth=2)
        cal.pack(padx=10, pady=10)
        
        def set_date():
            self.start_date_var.set(cal.get_date().strftime('%Y-%m-%d'))
            top.destroy()
        
        ttk.Button(top, text="OK", command=set_date).pack(pady=5)
    
    def pick_end_date(self):
        top = tk.Toplevel(self)
        top.title("Select End Date")
        cal = DateEntry(top, width=12, background='darkblue',
                        foreground='white', borderwidth=2)
        cal.pack(padx=10, pady=10)
        
        def set_date():
            self.end_date_var.set(cal.get_date().strftime('%Y-%m-%d'))
            top.destroy()
        
        ttk.Button(top, text="OK", command=set_date).pack(pady=5)
    
    def submit(self):
        self.result = {
            'staff_code': self.staff_code,
            'start_date': self.start_date_var.get(),
            'end_date': self.end_date_var.get(),
            'reason': self.reason_text.get("1.0", tk.END).strip()
        }
        self.destroy()
    
    def cancel(self):
        self.result = None
        self.destroy()

class CrmLeadDialog(tk.Toplevel):
    def __init__(self, parent, title, server_url, admin_pw, lead_data=None):
        super().__init__(parent)
        self.title(title)
        self.geometry("520x460")
        self.resizable(False, False)
        self.result = None
        self.server_url = server_url
        self.admin_pw = admin_pw

        
        self.targets = self._get_targets()
        self.staff   = self._get_staff()

        
        pad = dict(padx=8, pady=4)

        
        f = ttk.Frame(self); f.pack(fill=tk.X, **pad)
        ttk.Label(f, text="Name:").pack(side=tk.LEFT)
        self.e_name = ttk.Entry(f, width=40)
        self.e_name.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

        
        f = ttk.Frame(self); f.pack(fill=tk.X, **pad)
        ttk.Label(f, text="Phone:").pack(side=tk.LEFT)
        self.e_phone = ttk.Entry(f, width=40)
        self.e_phone.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

        
        f = ttk.Frame(self); f.pack(fill=tk.X, **pad)
        ttk.Label(f, text="Status:").pack(side=tk.LEFT)
        self.cb_status = ttk.Combobox(f, values=["New","Contacted","Qualified","Lost","Won"],
                                    state="readonly", width=37)
        self.cb_status.pack(side=tk.LEFT, padx=5)
        self.cb_status.set("New")

        
        f = ttk.Frame(self); f.pack(fill=tk.X, **pad)
        ttk.Label(f, text="Target:").pack(side=tk.LEFT)
        self.cb_target = ttk.Combobox(f, values=self.targets,
                                    state="readonly", width=37)
        self.cb_target.pack(side=tk.LEFT, padx=5)

        
        f = ttk.Frame(self); f.pack(fill=tk.X, **pad)
        ttk.Label(f, text="Assigned:").pack(side=tk.LEFT)
        self.cb_assign = ttk.Combobox(f, values=self.staff,
                                    state="readonly", width=37)
        self.cb_assign.pack(side=tk.LEFT, padx=5)

        
        f = ttk.Frame(self); f.pack(fill=tk.BOTH, expand=True, **pad)
        ttk.Label(f, text="Notes:").pack(anchor=tk.W)
        self.t_notes = tk.Text(f, height=8, wrap=tk.WORD)
        self.t_notes.pack(fill=tk.BOTH, expand=True)

        
        f = ttk.Frame(self); f.pack(fill=tk.X, **pad)
        ttk.Button(f, text="Save", command=self._save).pack(side=tk.RIGHT, padx=5)
        ttk.Button(f, text="Cancel", command=self.destroy).pack(side=tk.RIGHT)

        
        if lead_data:
            self.lead_id = lead_data.get('id')
            self.e_name.insert(0, lead_data.get('name',''))
            self.e_phone.insert(0, lead_data.get('phone',''))
            self.cb_status.set(lead_data.get('status','New'))
            self.cb_target.set(lead_data.get('target',''))
            self.cb_assign.set(lead_data.get('assigned_to',''))
            self.t_notes.insert('1.0', lead_data.get('notes',''))
        else:
            self.lead_id = None

    def _get_targets(self):
        try:
            r = requests.post(f"{self.server_url}/api/crm_get_targets",
                              json={"password": self.admin_pw}, timeout=5)
            return r.json().get('targets', [])
        except: return []

    def _get_staff(self):
        try:
            r = requests.post(f"{self.server_url}/api/get_staff",
                              json={"password": self.admin_pw}, timeout=5)
            data = r.json().get('data', [])
            return [f"{s['staff_code']} - {s['name']}" for s in data]
        except: return []

    def _save(self):
        payload = {
            "password": self.admin_pw,
            "name": self.e_name.get().strip(),
            "phone": self.e_phone.get().strip(),
            "status": self.cb_status.get(),
            "target": self.cb_target.get(),
            "assigned_to": self.cb_assign.get().split(' - ')[0] if self.cb_assign.get() else "",
            "notes": self.t_notes.get('1.0', tk.END).strip()
        }
        if self.lead_id:
            payload["lead_id"] = self.lead_id
            endpoint = "/api/crm_update_lead"
        else:
            endpoint = "/api/crm_add_lead"

        try:
            r = requests.post(f"{self.server_url}{endpoint}",
                              json=payload, timeout=8)
            resp = r.json()
            if resp.get('success'):
                self.result = True
                self.destroy()
            else:
                messagebox.showerror("Error", resp.get('message','Save failed'))
        except Exception as e:
            messagebox.showerror("Error", f"Save failed: {e}")
    
# ===================================================================
# === ADD THESE NEW CLASSES FOR THE ADMIN QUESTION EDITOR ===
# ===================================================================

class QuestionDetailDialog(tk.Toplevel):
    """Dialog for adding or editing a single question."""
    def __init__(self, parent, parent_db_id=None, existing_data=None):
        super().__init__(parent)
        self.title("Edit Question" if existing_data else "Add Question")
        self.geometry("450x400") # Made taller
        self.resizable(False, False)
        
        self.result = None
        self.parent_db_id = parent_db_id
        self.existing_data = existing_data

        pad = {'padx': 10, 'pady': 5}
        
        f_type = ttk.Frame(self); f_type.pack(fill='x', **pad)
        ttk.Label(f_type, text="Question Type:").pack(side=tk.LEFT, padx=(0, 10))
        self.type_var = tk.StringVar()
        self.type_combo = ttk.Combobox(f_type, textvariable=self.type_var, values=['dropdown', 'text'], state='readonly')
        self.type_combo.pack(side=tk.LEFT)
        self.type_combo.set('dropdown')
        self.type_combo.bind('<<ComboboxSelected>>', self.on_type_change)
        
        f_text = ttk.Frame(self); f_text.pack(fill='x', **pad)
        ttk.Label(f_text, text="Question Text:").pack(anchor='w')
        self.text_entry = ttk.Entry(f_text, font=("Arial", 10), width=60)
        self.text_entry.pack(fill='x', expand=True)

        f_na = ttk.Frame(self); f_na.pack(fill='x', **pad)
        ttk.Label(f_na, text="NA/No Answer Value:").pack(anchor='w')
        self.na_entry = ttk.Entry(f_na, font=("Arial", 10), width=60)
        self.na_entry.pack(fill='x', expand=True)
        
        self.f_opts = ttk.Frame(self); self.f_opts.pack(fill='both', expand=True, **pad)
        self.opts_label = ttk.Label(self.f_opts, text="Answer Options (one per line):")
        self.opts_label.pack(anchor='w')
        self.options_text = tk.Text(self.f_opts, height=8, width=60, font=("Arial", 10))
        self.options_text.pack(fill='both', expand=True, pady=(0, 5))

        f_btn = ttk.Frame(self); f_btn.pack(fill='x', **pad)
        ttk.Button(f_btn, text="Save", command=self._save).pack(side=tk.RIGHT)
        ttk.Button(f_btn, text="Cancel", command=self.destroy).pack(side=tk.RIGHT, padx=5)

        if existing_data:
            q_type = existing_data.get('type', 'dropdown')
            self.type_var.set(q_type)
            self.text_entry.insert(0, existing_data.get('text', ''))
            self.na_entry.insert(0, existing_data.get('na_value', 'NA'))
            options_list = json.loads(existing_data.get('options_json', '[]'))
            self.options_text.insert('1.0', "\n".join(options_list))
        else:
            self.na_entry.insert(0, "NA")
            
        self.on_type_change() # Call once to set initial state

    def on_type_change(self, event=None):
        """Hides/shows the options box based on question type."""
        if self.type_var.get() == 'text':
            self.f_opts.pack_forget()
            self.na_entry.delete(0, 'end')
            self.na_entry.insert(0, "(Empty text is NA)")
            self.na_entry.config(state='disabled')
        else: # dropdown
            self.f_opts.pack(fill='both', expand=True, padx=10, pady=5)
            self.na_entry.config(state='normal')
            if self.na_entry.get() == "(Empty text is NA)":
                self.na_entry.delete(0, 'end')
                self.na_entry.insert(0, "NA")

    def _save(self):
        question_text = self.text_entry.get().strip()
        q_type = self.type_var.get()
        na_value = "NA" # Default
        options_list = []
        
        if q_type == 'dropdown':
            na_value = self.na_entry.get().strip()
            if not question_text or not na_value:
                messagebox.showerror("Error", "Question Text and NA Value are required for Dropdowns.", parent=self)
                return
            options_list = [opt.strip() for opt in self.options_text.get('1.0', 'end').split('\n') if opt.strip()]
        else: # 'text'
            if not question_text:
                messagebox.showerror("Error", "Question Text is required.", parent=self)
                return
            na_value = "" # For 'text' type, NA is an empty string
        
        self.result = {
            'parent_id': self.parent_db_id,
            'question_text': question_text,
            'na_value': na_value,
            'question_type': q_type,
            'options_json': json.dumps(options_list, ensure_ascii=False)
        }
        
        if self.existing_data:
            self.result['id'] = self.existing_data.get('id')
            
        self.destroy()

class QuestionEditorDialog(tk.Toplevel):
    """Admin dialog to manage the entire question tree."""
    def __init__(self, parent, server_url, admin_pw):
        super().__init__(parent)
        self.title("Manage Clock-Out Questions")
        self.geometry("900x600")
        
        self.server_url = server_url
        self.admin_pw = admin_pw
        self.nodes_by_iid = {} # Map tree iid to db data

        # --- Main Layout ---
        main_frame = ttk.Frame(self)
        main_frame.pack(fill='both', expand=True)
        
        toolbar = ttk.Frame(main_frame)
        toolbar.pack(fill='x', padx=10, pady=5)
        
        tree_frame = ttk.Frame(main_frame)
        tree_frame.pack(fill='both', expand=True, padx=10, pady=5)
        
        # --- Toolbar Buttons ---
        ttk.Button(toolbar, text="Add Root Q", command=self.add_question_root).pack(side=tk.LEFT, padx=2)
        self.add_child_btn = ttk.Button(toolbar, text="Add Child Q", command=self.add_question_child, state='disabled')
        self.add_child_btn.pack(side=tk.LEFT, padx=2)
        self.edit_btn = ttk.Button(toolbar, text="Edit", command=self.edit_question, state='disabled')
        self.edit_btn.pack(side=tk.LEFT, padx=2)
        self.delete_btn = ttk.Button(toolbar, text="Delete", command=self.delete_question, state='disabled')
        self.delete_btn.pack(side=tk.LEFT, padx=2)
        
        ttk.Button(toolbar, text="Refresh", command=self.load_questions).pack(side=tk.LEFT, padx=10)
        
        self.move_up_btn = ttk.Button(toolbar, text="Move Up", command=lambda: self.move_question(-1), state='disabled')
        self.move_up_btn.pack(side=tk.LEFT, padx=(10, 2))
        self.move_down_btn = ttk.Button(toolbar, text="Move Down", command=lambda: self.move_question(1), state='disabled')
        self.move_down_btn.pack(side=tk.LEFT, padx=2)

        # --- Treeview ---
        self.tree = ttk.Treeview(tree_frame, columns=('type', 'na_value', 'options'), show='headings tree')
        self.tree.heading('#0', text='Question Text')
        self.tree.heading('type', text='Type')
        self.tree.heading('na_value', text='NA Value')
        self.tree.heading('options', text='Options')
        
        self.tree.column('#0', width=400, stretch=True)
        self.tree.column('type', width=80, stretch=False, anchor='center')
        self.tree.column('na_value', width=100, stretch=False)
        self.tree.column('options', width=250, stretch=True)
        
        vbar = ttk.Scrollbar(tree_frame, orient='vertical', command=self.tree.yview)
        hbar = ttk.Scrollbar(tree_frame, orient='horizontal', command=self.tree.xview)
        self.tree.configure(yscrollcommand=vbar.set, xscrollcommand=hbar.set)
        
        self.tree.grid(row=0, column=0, sticky='nsew')
        vbar.grid(row=0, column=1, sticky='ns')
        hbar.grid(row=1, column=0, sticky='ew')
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)
        
        self.tree.bind('<<TreeviewSelect>>', self.on_tree_select)
        
        self.load_questions()

    def _api_call(self, endpoint, payload):
        """Helper for making authenticated API calls."""
        try:
            full_payload = {"password": self.admin_pw, **payload}
            r = requests.post(f"{self.server_url}{endpoint}", json=full_payload, timeout=8)
            r.raise_for_status()
            data = r.json()
            if data.get('success'):
                return data
            else:
                messagebox.showerror("API Error", data.get('message', 'Unknown server error'), parent=self)
                return None
        except Exception as e:
            messagebox.showerror("Connection Error", f"Failed to call {endpoint}:\n{e}", parent=self)
            return None

    def load_questions(self):
        """Fetches flat list from server and builds the tree UI."""
        self.tree.delete(*self.tree.get_children())
        self.nodes_by_iid = {}
        
        data = self._api_call('/api/questions_get_all', {})
        if not data:
            return
            
        questions = data.get('questions', [])
        
        # Create a map of db_id -> tree_iid
        id_to_iid_map = {}
        
        # Pass 1: Insert all nodes, storing their iid
        all_q_data = {q['id']: q for q in questions}
        
        def insert_recursive(parent_db_id, parent_iid):
            children = [q for q in questions if q['parent_id'] == parent_db_id]
            for q in children:
                q_type = q.get('question_type', 'dropdown')
                
                try:
                    opts = json.loads(q['options_json'])
                    opts_display = f"{len(opts)} options" if q_type == 'dropdown' else "N/A (Text)"
                except:
                    opts = []
                    opts_display = "Invalid JSON"
                
                na_val = q['na_value'] if q_type == 'dropdown' else "(Empty Text)"
                
                iid = self.tree.insert(parent_iid, 'end', 
                    text=q['question_text'],
                    values=(q_type, na_val, opts_display),
                    open=True
                )
                q['options_list'] = opts # Store for editing
                self.nodes_by_iid[iid] = q # Map iid to full data dict
                id_to_iid_map[q['id']] = iid
                
                # Recurse
                insert_recursive(q['id'], iid)
        
        # Start recursion from root (parent_id is None)
        insert_recursive(None, '')
        self.on_tree_select(None) # Reset button states

    def on_tree_select(self, event):
        """Enable/disable buttons based on selection."""
        selected_iid = self._get_selected_iid()
        if not selected_iid:
            self.add_child_btn.config(state='disabled')
            self.edit_btn.config(state='disabled')
            self.delete_btn.config(state='disabled')
            self.move_up_btn.config(state='disabled')
            self.move_down_btn.config(state='disabled')
        else:
            self.add_child_btn.config(state='normal')
            self.edit_btn.config(state='normal')
            self.delete_btn.config(state='normal')
            self.move_up_btn.config(state='normal')
            self.move_down_btn.config(state='normal')

    def _get_selected_iid(self):
        try:
            return self.tree.selection()[0]
        except IndexError:
            return None

    def add_question_root(self):
        self.add_question(is_child=False)

    def add_question_child(self):
        self.add_question(is_child=True)

    def add_question(self, is_child):
        parent_db_id = None
        selected_iid = self._get_selected_iid()
        
        if is_child:
            if not selected_iid:
                messagebox.showerror("Error", "Please select a parent question first.", parent=self)
                return
            parent_db_id = self.nodes_by_iid[selected_iid]['id']
            
        dlg = QuestionDetailDialog(self, parent_db_id=parent_db_id)
        self.wait_window(dlg)
        
        if dlg.result:
            # Get max sort order for this parent
            parent_iid = self.tree.parent(selected_iid) if (is_child and selected_iid) else ''
            siblings = [self.nodes_by_iid[iid] for iid in self.tree.get_children(parent_iid)]
            next_order = max([s['sort_order'] for s in siblings] + [-1]) + 1
            dlg.result['sort_order'] = next_order
            
            if self._api_call('/api/questions_add', dlg.result):
                self.load_questions()

    def edit_question(self):
        selected_iid = self._get_selected_iid()
        if not selected_iid:
            return
            
        q_data = self.nodes_by_iid[selected_iid]
        
        # Prep existing data for the dialog
        existing = {
            'id': q_data['id'],
            'text': q_data['question_text'],
            'na_value': q_data['na_value'],
            'type': q_data.get('question_type', 'dropdown'),
            'options_json': json.dumps(q_data['options_list'], ensure_ascii=False)
        }
        
        dlg = QuestionDetailDialog(self, parent_db_id=q_data['parent_id'], existing_data=existing)
        self.wait_window(dlg)
        
        if dlg.result:
            if self._api_call('/api/questions_update', dlg.result):
                self.load_questions()

    def delete_question(self):
        selected_iid = self._get_selected_iid()
        if not selected_iid:
            return
            
        q_data = self.nodes_by_iid[selected_iid]
        
        if not messagebox.askyesno("Confirm Delete", 
            f"Are you sure you want to delete this question?\n\n'{q_data['question_text']}'\n\nThis will also delete ALL its child questions.",
            parent=self):
            return
            
        if self._api_call('/api/questions_delete', {'id': q_data['id']}):
            self.load_questions()
            
    def move_question(self, direction):
        selected_iid = self._get_selected_iid()
        if not selected_iid:
            return

        parent_iid = self.tree.parent(selected_iid)
        siblings_iids = self.tree.get_children(parent_iid)
        
        try:
            current_index = siblings_iids.index(selected_iid)
        except ValueError:
            return

        new_index = current_index + direction
        
        # Check bounds
        if new_index < 0 or new_index >= len(siblings_iids):
            return

        # Move in the tree UI
        self.tree.move(selected_iid, parent_iid, new_index)
        
        # Get new order of all siblings
        new_siblings_iids = self.tree.get_children(parent_iid)
        
        # Prepare payload for API
        orders_payload = []
        for i, iid in enumerate(new_siblings_iids):
            db_id = self.nodes_by_iid[iid]['id']
            orders_payload.append({'id': db_id, 'order': i})
            
        # Call API to save new order
        if not self._api_call('/api/questions_reorder', {'orders': orders_payload}):
            # If API fails, reload to revert changes
            self.load_questions()
class BarcodeGeneratorTab(ttk.Frame):
    def __init__(self, parent, app_instance):
        super().__init__(parent)
        self.app = app_instance
        self.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # Controls Frame
        controls_frame = ttk.LabelFrame(self, text="Generate Staff Barcode", padding=10)
        controls_frame.pack(fill=tk.X)

        ttk.Label(controls_frame, text="Select Staff:").pack(side=tk.LEFT, padx=5)
        
        self.staff_var = tk.StringVar()
        self.staff_combo = ttk.Combobox(controls_frame, textvariable=self.staff_var, width=30, state="readonly")
        self.staff_combo.pack(side=tk.LEFT, padx=5)
        
        ttk.Button(controls_frame, text="Generate & Preview", command=self.generate_barcode).pack(side=tk.LEFT, padx=5)
        ttk.Button(controls_frame, text="Print", command=self.open_for_print).pack(side=tk.LEFT, padx=5)
        ttk.Button(controls_frame, text="Refresh List", command=self.refresh_staff_list).pack(side=tk.LEFT, padx=5)

        # Preview Area
        self.preview_frame = ttk.LabelFrame(self, text="Preview", padding=20)
        self.preview_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # --- FIX ---
        # DO NOT call refresh_staff_list() here on startup.
        # The list will be blank until the user logs in and clicks "Refresh List".
        # This prevents the "admin password required" error on app launch.
        
        # Initialize a variable to hold the path of the generated barcode
        self.current_barcode_path = None

    def refresh_staff_list(self):
        """Fetch staff list from server and populate the dropdown."""
        # Use the password from the admin tab's entry field (self.app is AttendanceClient)
        password = self.app.password_entry.get().strip()

        # If no password is entered in the admin tab, show a message and exit
        if not password:
            messagebox.showwarning("Admin Password Required", "Please enter the admin password in the main Admin tab before refreshing the staff list.")
            self.staff_combo['values'] = []
            self.staff_combo.set('')
            return

        try:
            # Fetch staff data from the server using the correct endpoint
            response = requests.post(
                f"{self.app.server_url}/api/get_staff",
                json={"password": password},
                timeout=5
            )
            
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    staff_list = [f"{s['staff_code']} - {s['name']}" for s in data.get('data', [])]
                    self.staff_combo['values'] = staff_list
                    if staff_list:
                        self.staff_combo.current(0)  # Select the first staff member by default
                else:
                    messagebox.showerror("Server Error", data.get('message', 'Failed to fetch staff data'))
            else:
                messagebox.showerror("Connection Error", f"Server error: {response.status_code}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to fetch staff list: {str(e)}")

    def generate_barcode(self):
        """Generate barcode for the selected staff member with custom text."""
        if not self.staff_var.get():
            messagebox.showwarning("Warning", "Please select a staff member first.")
            return
            
        # Extract staff code and name from the "CODE - NAME" selection
        staff_full = self.staff_var.get()
        parts = staff_full.split(' - ', 1)  # Split only once
        staff_code = parts[0]
        staff_name = parts[1] if len(parts) > 1 else staff_code  # Use code if name missing
        
        try:
            # Get bundled font path (works in EXE and raw Python)
            import sys
            import os
            base_path = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
            font_path = os.path.join(base_path, 'arial.ttf')
            
            # Generate barcode without built-in text
            code128 = barcode.get_barcode_class('code128')
            barcode_img = code128(staff_code, writer=ImageWriter())
            
            # Save barcode to BytesIO without text
            barcode_bytes = io.BytesIO()
            barcode_img.write(barcode_bytes, options={'write_text': False})
            barcode_bytes.seek(0)
            
            # Open the barcode image
            img = Image.open(barcode_bytes)
            
            # Custom text: "CODE - NAME" or just "CODE" if name same/missing
            display_text = f"{staff_code} - {staff_name}" if staff_name != staff_code else staff_code
            
            # Apply Arabic reshaping/BiDi (using your existing helper)
            display_text = get_bidi_text(display_text)
            
            # Add space for text below (adjust height as needed)
            text_height = 30
            new_img = Image.new('RGB', (img.width, img.height + text_height), 'white')
            new_img.paste(img, (0, 0))
            
            # Draw the text
            draw = ImageDraw.Draw(new_img)
            font = ImageFont.truetype(font_path, 12)  # Size 12; adjust if needed
            text_width = draw.textlength(display_text, font=font)  # Pillow 10+ uses textlength
            draw.text(((img.width - text_width) / 2, img.height + 5), display_text, fill='black', font=font)
            
            # Save to temporary file for preview and printing (delete=False to avoid Windows delete issue)
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix='.png')
            new_img.save(tmp.name, format='PNG')
            self.current_barcode_path = tmp.name
            
            # Display in preview
            self._display_preview(self.current_barcode_path, staff_code)
            
        except Exception as e:
            messagebox.showerror("Error", f"Failed to generate barcode: {str(e)}")

    def _display_preview(self, image_path, staff_code):
        """Helper function to display the barcode image in the preview frame."""
        # Clear any previous preview
        for widget in self.preview_frame.winfo_children():
            widget.destroy()
            
        img = Image.open(image_path)
        photo = ImageTk.PhotoImage(img)
        
        # Create a label to hold the image
        label = ttk.Label(self.preview_frame, image=photo)
        label.image = photo  # Keep a reference to prevent garbage collection
        label.pack(pady=10)
        
        # Add staff info below the barcode
        staff_name = self.staff_var.get().split(' - ')[1] if ' - ' in self.staff_var.get() else "Unknown"
        info_label = ttk.Label(self.preview_frame, text=f"{staff_code}\n{staff_name}", font=("Arial", 12, "bold"))
        info_label.pack(pady=5)

    def open_for_print(self):
        """Show print dialog and print directly"""
        if not self.current_barcode_path or not os.path.exists(self.current_barcode_path):
            messagebox.showwarning("Warning", "Please generate a barcode first.")
            return
        
        try:
            # Get available printers
            response = requests.get(f"{self.app.server_url}/api/get_printers", timeout=5)
            if response.status_code != 200:
                messagebox.showerror("Error", "Failed to get printers")
                return
            
            printers = response.json().get('printers', [])
            
            if not printers:
                messagebox.showerror("Error", "No printers found")
                return
            
            # Show printer selection dialog
            printer_dialog = tk.Toplevel(self)
            printer_dialog.title("الطابعات")
            printer_dialog.geometry("400x200")
            printer_dialog.transient(self)
            printer_dialog.grab_set()
            
            ttk.Label(printer_dialog, text="اختار الطابعه:", font=("Arial", 12)).pack(pady=10)
            
            printer_var = tk.StringVar(value=printers[0])
            printer_combo = ttk.Combobox(printer_dialog, textvariable=printer_var, 
                                        values=printers, state="readonly", width=40)
            printer_combo.pack(pady=10)
            
            def do_print():
                selected_printer = printer_var.get()
                
                # Read barcode image
                with open(self.current_barcode_path, 'rb') as f:
                    image_data = base64.b64encode(f.read()).decode('utf-8')
                
                # Send print request
                print_response = requests.post(
                    f"{self.app.server_url}/api/print_barcode",
                    json={
                        'printer_name': selected_printer,
                        'barcode_image': image_data
                    },
                    timeout=10
                )
                
                if print_response.status_code == 200:
                    messagebox.showinfo("Success", "Barcode sent to printer!")
                    printer_dialog.destroy()
                else:
                    messagebox.showerror("Error", "Print failed")
            
            ttk.Button(printer_dialog, text="طباعه", command=do_print).pack(pady=10)
            ttk.Button(printer_dialog, text="الغاء", command=printer_dialog.destroy).pack()
            
        except Exception as e:
            messagebox.showerror("Error", f"Print error: {str(e)}")

            
class AttendanceClient:

    def discover_server_async(self):
        """Starts server discovery in a background thread"""
        if self.discovering:
            print("[DEBUG] Server discovery already in progress")
            return
        print("[DEBUG] Starting server discovery in background thread...")
        self.discovering = True
        thread = threading.Thread(target=self.discover_server, daemon=True)
        thread.start()
        print("[DEBUG] Background thread started")

    def start_connection_monitor(self):
        """Start the connection monitoring with improved offline detection"""
        self.connection_check_interval = 2000  # Start with 2 seconds
        self.consecutive_failures = 0
        self.last_successful_check = None
        self.check_connection()
        self.root.after(self.connection_check_interval, self.start_connection_monitor)

    def __init__(self, root):
        self.root = root
        self.root.title("🔐 نظام إدارة الحضور والانصراف")
        self.root.geometry("1200x800")
        self.root.withdraw()  # Hide window initially during server discovery and login
        
        # Show a minimal window for server discovery, hide main content
        self.root.deiconify()  # Show now, but we'll show loading screen
        self.root.title("جاري البحث عن الخادم...")
        
        # --- State Variables ---
        self.server_url = None  # Will be discovered automatically
        self.current_user = None  # Will hold user data after login
        self.password = None      # Will hold the password for admin actions
        self.discovering = False
        self.login_dialog = None  # Keep track of login dialog
        
        # --- Admin Session Variables ---
        self.admin_timer = None
        self.admin_last_activity = None
        self.admin_timeout = 900  # 15 minutes in seconds
        self.offline_mode = False
        self.connection_check_interval = 2000
        self.consecutive_failures = 0
        self.last_successful_check = None
        self.connected = False
        self.user_session = None
        # Add notification manager
        self.notification_manager = NotificationManager()
        
        # Add discovered servers list
        self.discovered_servers = []

        # --- Offline Sync Manager ---
        client_id = str(uuid.uuid4())[:8]  # Unique ID for this client
        if OfflineSyncManager:
            try:
                self.offline_manager = OfflineSyncManager(f"crm_client_{client_id}")
            except Exception as e:
                print(f"[WARNING] Could not initialize offline manager: {e}")
                self.offline_manager = None
        else:
            self.offline_manager = None
        
        # --- Admin Tab References (initialized as None, populated in setup_admin_tab) ---
        self.attendance_data_tab = None
        self.staff_management_tab = None
        self.shift_management_tab = None
        self.holiday_management_tab = None
        self.leave_management_tab = None
        self.dashboard_tab = None
        self.settings_tab = None
        self.audit_log_tab = None
        self.detailed_report_tab = None
        self.notes_export_tab = None
        self.category_manager_tab = None
        self.barcode_tab = None
        self.user_manager_tab = None
        self.admin_notebook = None
        self.admin_tab = None
        self.category_widget = None
        self.barcode_generator = None

        # --- Start auto-discovery of server in background AFTER event loop starts ---
        # Schedule discovery to start after the event loop begins
        print("[DEBUG] Scheduling server discovery to start after event loop begins...")
        self.root.after(100, self.discover_server_async)

        # Show a loading screen while discovering
        self._show_loading_screen()

    def _show_loading_screen(self):
        """Display minimal loading indicator while discovering server"""
        # Clear root window
        for widget in self.root.winfo_children():
            widget.destroy()
        
        # Create simple loading frame with spinner
        loading_frame = tk.Frame(self.root, bg="#f0f4f8")
        loading_frame.pack(fill=tk.BOTH, expand=True)
        
        # Animated loading spinner
        self.loading_dots = 0
        self.loading_label = tk.Label(
            loading_frame, 
            text="Connecting to server...", 
            font=("Arial", 12),
            bg="#f0f4f8", 
            fg="#2c3e50"
        )
        self.loading_label.pack(expand=True)
        
        def animate_loading():
            if hasattr(self, 'loading_label') and self.loading_label.winfo_exists():
                dots = "." * (self.loading_dots % 4)
                self.loading_label.config(text=f"Connecting to server{dots}")
                self.loading_dots += 1
                self.root.after(300, animate_loading)
        
        animate_loading()
        self.root.update()

    def show_login(self):
        """Trigger login flow - handles discovery fallback"""
        if not self.server_url:
            if self.discovering:
                # Still discovering - wait a bit more
                self.root.after(500, self.show_login)
                return
            
            # Discovery failed - ask user
            result = messagebox.askretrycancel(
                "Server Not Found",
                "Could not automatically find the server.\n\nRetry discovery or enter IP manually?"
            )
            if result:
                print("[DEBUG] User chose to retry server discovery")
                self.discovering = False
                self.discover_server_async()
                self.root.after(1000, self.show_login)
            else:
                ip = simpledialog.askstring(
                    "Manual Server Entry",
                    "Enter server IP address (e.g., 192.168.1.130):\n\nDefault port: 5000"
                )
                if ip:
                    self.server_url = f"http://{ip}:5000"
                    print(f"[DEBUG] Server manually set to: {self.server_url}")
                    self.root.after(100, self._show_login_safe)
                else:
                    print("[DEBUG] User cancelled manual entry")
                    self.root.destroy()
            return
        
        # Server is ready, show login
        self.root.after(100, self._show_login_safe)

    def _show_server_selection(self):
        """Show server selection dialog when multiple servers found"""
        # Clear loading screen
        for widget in self.root.winfo_children():
            widget.destroy()
        
        self.root.title("اختيار الخادم - Server Selection")
        self.root.geometry("500x300")
        
        main_frame = tk.Frame(self.root, bg="#f0f4f8")
        main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)
        
        # Title
        title_label = tk.Label(
            main_frame,
            text="🌐 تم العثور على عدة خوادم\nMultiple Servers Found",
            font=("Arial", 14, "bold"),
            bg="#f0f4f8",
            fg="#2c3e50"
        )
        title_label.pack(pady=(10, 20))
        
        # Server selection
        select_frame = tk.Frame(main_frame, bg="#f0f4f8")
        select_frame.pack(fill=tk.X, pady=10)
        
        tk.Label(
            select_frame,
            text="اختر الخادم | Select Server:",
            font=("Arial", 11, "bold"),
            bg="#f0f4f8"
        ).pack(anchor=tk.W, pady=5)
        
        # Create dropdown with server info
        server_options = [
            f"{s['hostname']} ({s['ip']})" 
            for s in self.discovered_servers
        ]
        
        self.server_var = tk.StringVar()
        server_dropdown = ttk.Combobox(
            select_frame,
            textvariable=self.server_var,
            values=server_options,
            state="readonly",
            font=("Arial", 10),
            width=40
        )
        server_dropdown.pack(fill=tk.X, pady=5)
        server_dropdown.current(0)  # Select first by default
        
        # Connect button
        def connect_to_selected():
            selected_index = server_dropdown.current()
            self.server_url = self.discovered_servers[selected_index]['url']
            self.on_server_found()
        
        connect_btn = tk.Button(
            main_frame,
            text="✓ اتصال | Connect",
            command=connect_to_selected,
            font=("Arial", 12, "bold"),
            bg="#27ae60",
            fg="white",
            relief=tk.FLAT,
            cursor="hand2",
            pady=10
        )
        connect_btn.pack(pady=20)

    def authenticate_user(self, username, password):
        """Enhanced authentication with notification"""
        try:
            response = requests.post(
                f"{self.server_url}/api/login",
                json={"username": username.lower(), "password": password},
                timeout=5
            )

            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    self.current_user = data.get('user')
                    self.password = password
                    
                    # Show welcome notification
                    now = datetime.now()
                    current_time = now.strftime("%I:%M %p")
                    current_day = now.strftime("%A, %B %d, %Y")
                    
                    user_name = self.current_user.get('username', 'User')
                    
                    self.notification_manager.show_notification(
                        "✅ تسجيل دخول ناجح | Login Successful",
                        f"Welcome {user_name}\n\nThe Current time is {current_time} | Today is {current_day}",
                        duration=8
                    )
                    
                    self.show_main_ui()
                else:
                    messagebox.showerror("Login Failed", data.get('message', 'Invalid credentials'))
                    self.show_login()
            else:
                messagebox.showerror("Login Failed", f"Server error: {response.status_code}")
                self.show_login()

        except requests.exceptions.RequestException as e:
            messagebox.showerror("Connection Error", f"Failed to connect to server: {str(e)}")
            self.show_login()

    def show_main_ui(self):
        """Fixed UI with proper status bar positioning"""
        try:
            print("[DEBUG] Building main application UI after successful authentication")
            
            # Clear login screen
            self.root.unbind('<Return>')
            for widget in self.root.winfo_children():
                widget.destroy()

            # Main container
            main_container = ttk.Frame(self.root)
            main_container.pack(fill=tk.BOTH, expand=True)
            
            # === CRITICAL FIX: Status bar FIRST, then notebook ===
            status_frame = ttk.Frame(main_container, relief=tk.RIDGE, borderwidth=1)
            status_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=(0, 0))  # Pack at bottom FIRST

            # Show welcome notification
            now = datetime.now()
            current_time = now.strftime("%I:%M %p")
            # Logged in label
            self.status_label = ttk.Label(
                status_frame, 
                text=f"المستخدم: {self.current_user.get('username')}", 
                relief=tk.SUNKEN, 
                anchor=tk.W,
                font=("Arial", 10, "bold")
            )
            self.status_label.pack(side=tk.LEFT, padx=(5, 10), pady=2)

            # Server IP
            from urllib.parse import urlparse
            server_netloc = urlparse(self.server_url).netloc
            server_ip_label = tk.Label(
                status_frame, 
                text=f"Server: {server_netloc}", 
                fg="green", 
                font=("Arial", 9, "bold")
            )
            server_ip_label.pack(side=tk.LEFT, padx=(0, 10), pady=2)

            # Connection status
            self.connection_status_label = tk.Label(
                status_frame, 
                text="● جاري البحث", 
                fg="orange", 
                font=("Arial", 9, "bold")
            )
            self.connection_status_label.pack(side=tk.LEFT, padx=(0, 10), pady=2)

            # Logout button
            logout_button = ttk.Button(
                status_frame, 
                text="Logout", 
                command=self.logout
            )
            logout_button.pack(side=tk.RIGHT, padx=5, pady=2)

            # Notebook for tabs (pack AFTER status bar)
            self.notebook = ttk.Notebook(main_container)
            self.notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

            # ... Create all tabs (same as before) ...
            permissions = self.current_user.get('permissions', {})
            allowed_tabs = permissions.get('tabs', [])
            allowed_admin_tabs = permissions.get('admin_tabs', [])

            self.attendance_tab = None
            self.scanner_tab = None
            self.product_manager_tab = None
            self.qa_tab = None
            self.admin_tab = None

            if 'attendance' in allowed_tabs:
                self.attendance_tab = ttk.Frame(self.notebook)
                self.notebook.add(self.attendance_tab, text="الحضور")
                self.setup_attendance_tab()

            if 'scanner' in allowed_tabs:
                self.scanner_tab = ttk.Frame(self.notebook)
                self.notebook.add(self.scanner_tab, text="ماسح ضوئي")
                try:
                    from scanner_client_widget import ProductScannerWidget
                    self.scanner_widget = ProductScannerWidget(self.scanner_tab, server_url=self.server_url)
                except Exception as e:
                    print(f"[ERROR] Failed to load ProductScannerWidget: {e}")
                    ttk.Label(self.scanner_tab, text=f"Error loading scanner: {e}").pack(padx=20, pady=20)

            if 'product_manager' in allowed_tabs:
                self.product_manager_tab = ttk.Frame(self.notebook)
                self.notebook.add(self.product_manager_tab, text="إدارة المنتجات")
                if ProductManagerWidget:
                    try:
                        ProductManagerWidget(self.product_manager_tab, server_url=self.server_url)
                    except Exception as e:
                        print(f"[ERROR] Failed to load ProductManagerWidget: {e}")

            if 'qa' in allowed_tabs:
                self.qa_tab = ttk.Frame(self.notebook)
                self.notebook.add(self.qa_tab, text="الأسئلة والأجوبة")
                try:
                    from qa_widget import ProductQAWidget
                    self.qa_widget = ProductQAWidget(self.qa_tab, server_url=self.server_url)
                except Exception as e:
                    print(f"[ERROR] Failed to load ProductQAWidget: {e}")

            if allowed_admin_tabs:
                self.admin_tab = ttk.Frame(self.notebook)
                self.notebook.add(self.admin_tab, text="الإدارة")
                self.setup_admin_tab()

            # Start monitoring
            self.is_monitoring = True
            self.monitor_thread = threading.Thread(target=self._monitor_connection, daemon=True)
            self.monitor_thread.start()
            
            # Show window
            self.root.deiconify()
            self.root.update()

            # Set window size
            self.root.geometry("1200x800+100+100")
            self.root.resizable(True, True)
            self.root.state('zoomed')
            
            # Force status bar to stay on top
            status_frame.lift()
            
            # Close handler
            def on_closing():
                if messagebox.askyesno("الخروج", "هل أنت متأكد أنك تريد الخروج ؟"):
                    self.is_monitoring = False
                    self.root.quit()
                    self.root.destroy()

            self.root.protocol("WM_DELETE_WINDOW", on_closing)
        
        except Exception as e:
            messagebox.showerror("UI Error", f"Failed to create main UI: {str(e)}")
            import traceback
            traceback.print_exc()
            self.show_login()

    def _update_status_ui(self, status_text, status_color):
        """Safely updates the connection status label from the main thread."""
        # This method is called by root.after() to ensure thread safety
        if hasattr(self, 'connection_status_label'):
            self.connection_status_label.config(text=status_text, foreground=status_color)

    def _monitor_connection(self):
        """Enhanced monitoring with disconnection notifications"""
        was_connected = True
        
        while getattr(self, 'is_monitoring', False):
            try:
                requests.post(f"{self.server_url}/api/get_staff", json={"password": ""}, timeout=3)
                
                if not was_connected:
                    # Just reconnected
                    self.notification_manager.show_notification(
                        "✅ اتصال مستعاد | Connection Restored",
                        f"Connection to server restored\n{self.server_url}",
                        duration=5
                    )
                    was_connected = True
                
                self.root.after(0, self._update_status_ui, "● متصل", "green")
                
            except requests.exceptions.RequestException:
                if was_connected:
                    # Just disconnected
                    self.notification_manager.show_notification(
                        "⚠️ فقد الاتصال | Connection Lost",
                        f"Connection to server lost\n{self.server_url}\n\nTrying to reconnect...",
                        duration=10
                    )
                    was_connected = False
                
                self.root.after(0, self._update_status_ui, "● غير متصل", "red")
            
            time.sleep(10)

    def logout(self):
        """Resets user state and exits application."""
        if not messagebox.askyesno("تأكيد الخروج", "هل أنت متأكد أنك تريد تسجيل الخروج؟"):
            return
        
        self.current_user = None
        self.password = None
        self.is_monitoring = False
        
        # Clear UI
        for widget in self.root.winfo_children():
            widget.destroy()
        
        # EXIT APPLICATION
        self.root.quit()
        self.root.destroy()
    
    def get_server_url(self):
        """Return current server URL for child widgets"""
        return getattr(self, 'server_url', None)

    @property
    def current_staff_code(self):
        
        return self.code_entry.get().strip().lower()
    def manual_connect(self):
        
        ip = self.server_ip_entry.get().strip()
        if not ip:
            messagebox.showerror("Error", "Please enter a server IP address")
            return
        
        try:
            response = requests.get(f"http://{ip}:5000/api/server_info", timeout=5)
            if response.status_code == 200:
                try:
                    data = response.json()
                    if data.get('success'):
                        self.server_url = f"http://{ip}:5000"
                        self.on_server_found()
                    else:
                        messagebox.showerror("Error", "Server not responding correctly")
                except json.JSONDecodeError:
                    messagebox.showerror("Error", "Server returned invalid response")
            elif response.status_code == 404:
                messagebox.showerror("Error", "API endpoint not found (404). The server might be running an older version or missing the /api/server_info endpoint.")
            elif response.status_code == 405:
                messagebox.showerror("Error", "Method not allowed (405). The server might be running an older version or not supporting GET requests for this endpoint.")
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

        self.show_login()
    def open_question_editor(self):
        pw = self._admin_pw()
        if not pw:
            return
        
        # Pass admin password to the dialog
        dialog = QuestionEditorDialog(self.root, self.server_url, pw)
        self.root.wait_window(dialog)

    def create_backup(self):
        
        if not self.server_url:
            messagebox.showerror("Error", "Not connected to server")
            return
        
        filename = filedialog.asksaveasfilename(
            defaultextension=".db",
            filetypes=[("Database files", "*.db"), ("All files", "*.*")],
            initialfile=f"attendance_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        )
        
        if not filename:
            return
        
        try:
            
            response = requests.post(f"{self.server_url}/api/create_backup", 
                                json={"path": filename}, timeout=30)
            
            if response.json().get('success'):
                self.backup_status.config(text=f"Backup saved to: {filename}", foreground="green")
            else:
                self.backup_status.config(text="Backup failed", foreground="red")
        except Exception as e:
            self.backup_status.config(text=f"Backup failed: {str(e)}", foreground="red")

    def refresh_quick_stats(self):
        """Update the quick stats widget"""
        if not self.server_url:
            return
        
        try:
            # Get today's data
            today = datetime.now().strftime('%Y-%m-%d')
            
            # Try to get staff list for total count
            staff_resp = requests.post(
                f"{self.server_url}/api/get_staff",
                json={"password": ""},
                timeout=2
            )
            total_staff = len(staff_resp.json().get('data', [])) if staff_resp.ok else 0
            
            # Get today's attendance
            att_resp = requests.post(
                f"{self.server_url}/api/get_attendance",
                json={"password": "", "start_date": today, "end_date": today},
                timeout=2
            )
            
            if att_resp.ok and att_resp.json().get('success'):
                records = att_resp.json().get('data', [])
                
                # Count clocked in (no clock out)
                clocked_in = sum(1 for r in records if not r.get('clock_out') or r.get('clock_out') == 'Active')
                
                # Count on break
                on_break = sum(1 for r in records if r.get('session_type') == 'break' and 
                            (not r.get('clock_out') or r.get('clock_out') == 'Active'))
                
                # Calculate today's cost
                total_cost = 0
                for r in records:
                    hours = r.get('hours', 0)
                    rate = r.get('hourly_rate', 0)
                    if r.get('session_type') == 'work':
                        total_cost += hours * rate
                
                # This month's hours
                month_start = datetime.now().replace(day=1).strftime('%Y-%m-%d')
                month_resp = requests.post(
                    f"{self.server_url}/api/get_attendance",
                    json={"password": "", "start_date": month_start, "end_date": today},
                    timeout=2
                )
                
                month_hours = 0
                if month_resp.ok and month_resp.json().get('success'):
                    month_records = month_resp.json().get('data', [])
                    month_hours = sum(r.get('hours', 0) for r in month_records if r.get('session_type') == 'work')
                
                # Update UI
                self.stat_clocked_in.config(text=f"{clocked_in}/{total_staff}")
                self.stat_on_break.config(text=str(on_break))
                self.stat_today_cost.config(text=f"${total_cost:.2f}")
                self.stat_this_month.config(text=f"{month_hours:.0f} hrs")
                
            else:
                self.stat_clocked_in.config(text="N/A")
                
        except Exception as e:
            print(f"[ERROR] Stats refresh failed: {e}")

    def refresh_activity_feed(self):
        """Update the recent activity feed"""
        if not self.server_url:
            return
        
        try:
            today = datetime.now().strftime('%Y-%m-%d')
            
            response = requests.post(
                f"{self.server_url}/api/get_attendance",
                json={"password": "", "start_date": today, "end_date": today},
                timeout=2
            )
            
            if response.ok and response.json().get('success'):
                records = response.json().get('data', [])
                
                # Sort by most recent first
                records.sort(key=lambda x: x.get('clock_in', ''), reverse=True)
                
                # Build activity log
                activities = []
                for r in records[:15]:  # Last 15 actions
                    name = r.get('name', 'Unknown')
                    code = r.get('staff_code', '')
                    clock_in = r.get('clock_in', '')
                    clock_out = r.get('clock_out', '')
                    session = r.get('session_type', 'work')
                    
                    # Parse time
                    try:
                        time_str = clock_in.split('T')[1].split('.')[0] if 'T' in clock_in else clock_in.split(' ')[1]
                    except:
                        time_str = clock_in[:8] if len(clock_in) >= 8 else clock_in
                    
                    # Create activity entry
                    if clock_out and clock_out != 'Active':
                        icon = "✅" if session == 'work' else "☕"
                        action = "clocked out" if session == 'work' else "ended break"
                        try:
                            out_time = clock_out.split('T')[1].split('.')[0] if 'T' in clock_out else clock_out.split(' ')[1]
                        except:
                            out_time = clock_out[:8] if len(clock_out) >= 8 else clock_out
                        activities.append(f"{icon} {name} ({code}) {action} at {out_time}")
                    else:
                        icon = "🔵" if session == 'work' else "☕"
                        action = "clocked in" if session == 'work' else "started break"
                        activities.append(f"{icon} {name} ({code}) {action} at {time_str}")
                
                # Update text widget
                self.activity_text.config(state='normal')
                self.activity_text.delete('1.0', tk.END)
                
                if activities:
                    self.activity_text.insert('1.0', '\n'.join(activities))
                else:
                    self.activity_text.insert('1.0', 'No activity today yet.')
                
                self.activity_text.config(state='disabled')
                
        except Exception as e:
            print(f"[ERROR] Activity feed refresh failed: {e}")

    def check_birthdays(self):
        """Check for staff birthdays this month"""
        try:
            response = requests.post(
                f"{self.server_url}/api/get_staff",
                json={"password": ""},
                timeout=5
            )
            
            if not (response.ok and response.json().get('success')):
                messagebox.showerror("Error", "Failed to fetch staff data")
                return
            
            staff_list = response.json().get('data', [])
            
            # For now, show placeholder - you'd need to add birthday field to staff
            today = datetime.now()
            current_month = today.month
            
            # This would work if you add 'birthday' field to staff table
            birthdays_this_month = []
            
            msg = "🎂 Birthday Reminder\n\n"
            if birthdays_this_month:
                for staff in birthdays_this_month:
                    msg += f"• {staff['name']} - {staff['birthday']}\n"
            else:
                msg += "Feature needs 'birthday' field added to staff.\n\n"
                msg += "Would you like me to add this field?"
            
            messagebox.showinfo("Birthdays", msg)
            
        except Exception as e:
            messagebox.showerror("Error", f"Failed: {e}")

    def send_whatsapp_summary(self):
        """Send today's attendance summary via WhatsApp"""
        try:
            today = datetime.now().strftime('%Y-%m-%d')
            
            # Get WhatsApp group name
            group_resp = requests.get(f"{self.server_url}/api/get_wa_group", timeout=2)
            group_name = group_resp.json().get('group_name', '') if group_resp.ok else ''
            
            if not group_name:
                messagebox.showinfo("WhatsApp", "No WhatsApp group configured.\nGo to Admin > Settings to set it up.")
                return
            
            # Get today's data
            att_resp = requests.post(
                f"{self.server_url}/api/get_attendance",
                json={"password": "", "start_date": today, "end_date": today},
                timeout=5
            )
            
            if not (att_resp.ok and att_resp.json().get('success')):
                messagebox.showerror("Error", "Failed to fetch attendance data")
                return
            
            records = att_resp.json().get('data', [])
            
            # Build summary message
            clocked_in = [r for r in records if not r.get('clock_out') or r.get('clock_out') == 'Active']
            clocked_out = [r for r in records if r.get('clock_out') and r.get('clock_out') != 'Active']
            
            message = f"📊 *Attendance Summary - {today}*\n\n"
            message += f"✅ Clocked In: {len(clocked_in)}\n"
            message += f"🏠 Clocked Out: {len(clocked_out)}\n\n"
            
            if clocked_in:
                message += "*Currently Working:*\n"
                for r in clocked_in[:10]:  # Max 10
                    message += f"• {r.get('name')} ({r.get('staff_code')})\n"
            
            # URL encode and open WhatsApp
            import urllib.parse
            encoded_msg = urllib.parse.quote(message)
            whatsapp_url = f"https://web.whatsapp.com/send?text={encoded_msg}"
            
            # Copy to clipboard too
            self.root.clipboard_clear()
            self.root.clipboard_append(message)
            
            # Open WhatsApp Web
            webbrowser.open(whatsapp_url)
            
            messagebox.showinfo("WhatsApp", 
                            f"Summary copied to clipboard!\n\n"
                            f"WhatsApp Web opened.\n"
                            f"Find '{group_name}' and paste (Ctrl+V)")
            
        except Exception as e:
            messagebox.showerror("Error", f"Failed to send summary: {e}")

    def show_attendance_calendar(self):
        """Show monthly attendance calendar heatmap"""
        try:
            # Get current month data
            today = datetime.now()
            month_start = today.replace(day=1).strftime('%Y-%m-%d')
            month_end = today.strftime('%Y-%m-%d')
            
            response = requests.post(
                f"{self.server_url}/api/get_attendance",
                json={"password": "", "start_date": month_start, "end_date": month_end},
                timeout=5
            )
            
            if not (response.ok and response.json().get('success')):
                messagebox.showerror("Error", "Failed to fetch attendance data")
                return
            
            records = response.json().get('data', [])
            
            # Count attendance per day
            from collections import defaultdict
            daily_counts = defaultdict(int)
            
            for r in records:
                clock_in = r.get('clock_in', '')
                try:
                    date = clock_in.split('T')[0] if 'T' in clock_in else clock_in.split(' ')[0]
                    daily_counts[date] += 1
                except:
                    pass
            
            # Create calendar window
            cal_window = tk.Toplevel(self.root)
            cal_window.title(f"📅 Attendance Calendar - {today.strftime('%B %Y')}")
            cal_window.geometry("800x600")
            
            canvas = tk.Canvas(cal_window, bg='white')
            canvas.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)
            
            # Draw calendar grid
            import calendar
            cal = calendar.monthcalendar(today.year, today.month)
            
            cell_width = 100
            cell_height = 80
            start_x = 50
            start_y = 80
            
            # Draw header
            days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
            for i, day in enumerate(days):
                canvas.create_text(start_x + i * cell_width + cell_width//2, 40, 
                                text=day, font=("Arial", 12, "bold"))
            
            # Draw days
            max_attendance = max(daily_counts.values()) if daily_counts else 1
            
            for week_idx, week in enumerate(cal):
                for day_idx, day in enumerate(week):
                    if day == 0:
                        continue
                    
                    x = start_x + day_idx * cell_width
                    y = start_y + week_idx * cell_height
                    
                    # Check attendance count
                    date_str = f"{today.year}-{today.month:02d}-{day:02d}"
                    count = daily_counts.get(date_str, 0)
                    
                    # Color based on attendance
                    if count == 0:
                        color = '#f0f0f0'
                    else:
                        intensity = min(count / max_attendance, 1.0)
                        green = int(255 * (1 - intensity))
                        color = f'#{green:02x}ff{green:02x}'
                    
                    # Draw cell
                    canvas.create_rectangle(x, y, x + cell_width, y + cell_height, 
                                        fill=color, outline='gray')
                    canvas.create_text(x + 10, y + 10, text=str(day), 
                                    font=("Arial", 14, "bold"), anchor='nw')
                    if count > 0:
                        canvas.create_text(x + cell_width//2, y + cell_height//2 + 10, 
                                        text=f"{count} staff", font=("Arial", 10))
            
            # Legend
            canvas.create_text(start_x, start_y + len(cal) * cell_height + 30,
                            text="Color intensity = number of staff present",
                            font=("Arial", 10, "italic"), anchor='w')
            
        except Exception as e:
            messagebox.showerror("Error", f"Failed to show calendar: {e}")

    def check_connection(self):
        """Improved connection check with health verification"""
        if not self.server_url:
            self._set_offline_mode(True, "No server URL configured")
            return
        
        # Try up to 2 times with the health check
        max_retries = 2
        connected = False
        error_message = ""
        
        for attempt in range(max_retries):
            is_healthy, message = self.check_server_health()
            if is_healthy:
                connected = True
                break
            else:
                error_message = message
        
        # Update connection status based on results
        if connected:
            self._set_offline_mode(False)
            self.consecutive_failures = 0
            self.last_successful_check = datetime.now()
            self.connection_check_interval = 5000
        else:
            self.consecutive_failures += 1
            self._set_offline_mode(True, error_message)
            self.connection_check_interval = min(5000 * (2 ** min(self.consecutive_failures, 3)), 30000)
        
        self.check_staff_status()

    def _set_offline_mode(self, is_offline, message=""):
        """Set the offline mode and update UI accordingly"""
        was_offline = getattr(self, 'offline_mode', True)
        self.offline_mode = is_offline
        
        if was_offline != is_offline:
            if is_offline:
                self.connection_status.config(
                    text=f"لا يوجد اتصال بالشبكه: {message}" if message else "لا يوجد اتصال بالشبكه", 
                    foreground="red"
                )
                self.break_button.config(state="disabled")
                self.leave_button.config(state="disabled")
                self.notebook.tab(1, state="disabled")
            else:
                self.connection_status.config(text=f"Connected to {self.server_url}", foreground="green")
                if self.current_staff_code:
                    self.break_button.config(state="normal")
                    self.leave_button.config(state="normal")
                self.notebook.tab(1, state="normal")
                # Auto-sync when coming back online
                if self.offline_manager:
                    threading.Thread(target=self._background_sync, daemon=True).start()

    def _background_sync(self):
        """Sync offline data in background"""
        if not self.server_url or not self.offline_manager:
            return
        try:
            unsynced = self.offline_manager.get_unsynced_attendance()
            for record in unsynced:
                try:
                    staff_code = record.get('staff_code')
                    clock_out = record.get('clock_out')
                    notes = record.get('notes', '{}')
                    
                    if clock_out:
                        # This was a clock out
                        requests.post(f"{self.server_url}/api/clock_out",
                                    json={"staff_code": staff_code, "notes": notes}, timeout=5)
                    else:
                        # This was a clock in
                        requests.post(f"{self.server_url}/api/clock_in",
                                    json={"staff_code": staff_code}, timeout=5)
                    
                    # Mark as synced
                    self.offline_manager._mark_change_synced(record['id'])
                except:
                    continue
        except:
            pass


    def save_offline_data(self, action, staff_code, notes=""):
        
        if not os.path.exists(self.offline_data_file):
            with open(self.offline_data_file, 'w') as f:
                json.dump([], f)
        
        with open(self.offline_data_file, 'r') as f:
            data = json.load(f)
        
        data.append({
            "action": action,
            "staff_code": staff_code,
            "notes": notes,
            "timestamp": datetime.now().isoformat(),
            "synced": False
        })
        
        with open(self.offline_data_file, 'w') as f:
            json.dump(data, f)

    
    def sync_offline_data(self):
        
        if not os.path.exists(self.offline_data_file):
            return
        
        with open(self.offline_data_file, 'r') as f:
            data = json.load(f)
        
        unsynced = [item for item in data if not item.get("synced", False)]
        
        for item in unsynced:
            try:
                if item["action"] == "clock_in":
                    requests.post(f"{self.server_url}/api/clock_in", 
                                json={"staff_code": item["staff_code"]}, timeout=5)
                elif item["action"] == "clock_out":
                    requests.post(f"{self.server_url}/api/clock_out", 
                                json={"staff_code": item["staff_code"], "notes": item["notes"]}, timeout=5)
                
                
                item["synced"] = True
            except:
                continue  
        
        
        with open(self.offline_data_file, 'w') as f:
            json.dump(data, f)

    def discover_server(self):
        """Enhanced server discovery - finds ALL servers and remembers new ones"""
        discovered = []
        
        # Load previously known IPs
        common_ips_file = Path.home() / '.local' / 'share' / 'crm_client' / 'known_servers.json'
        common_ips_file.parent.mkdir(parents=True, exist_ok=True)
        
        known_ips = []
        if common_ips_file.exists():
            try:
                with open(common_ips_file, 'r') as f:
                    known_ips = json.load(f)
            except:
                known_ips = []
        
        # Default common IPs
        default_ips = [
            "192.168.1.130", "192.168.1.6", "192.168.1.101",
            "192.168.0.1", "192.168.0.100", "127.0.0.1"
        ]
        
        # Merge and deduplicate
        common_ips = list(set(default_ips + known_ips))
        
        try:
            # Get local IP
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            local_ip = s.getsockname()[0]
            s.close()
            
            if local_ip not in common_ips:
                common_ips.insert(0, local_ip)
            
            print("[DEBUG] Scanning known servers...")
            
            # Check known IPs first (fast)
            for ip in common_ips:
                try:
                    response = requests.get(f"http://{ip}:5000/api/server_info", timeout=0.5)
                    if response.status_code == 200:
                        data = response.json()
                        if data.get('success'):
                            try:
                                hostname = socket.gethostbyaddr(ip)[0]
                            except:
                                hostname = f"Server-{ip}"
                            
                            discovered.append({
                                'ip': ip,
                                'hostname': hostname,
                                'url': f"http://{ip}:5000"
                            })
                            print(f"[INFO] Found server at {ip} ({hostname})")
                except:
                    pass
            
            self.discovered_servers = discovered
            
            if discovered:
                # Save newly discovered IPs
                new_ips = [s['ip'] for s in discovered if s['ip'] not in known_ips]
                if new_ips:
                    updated_ips = list(set(known_ips + new_ips))
                    with open(common_ips_file, 'w') as f:
                        json.dump(updated_ips, f)
                    print(f"[INFO] Saved {len(new_ips)} new server IPs")
                
                # If only one server, use it
                if len(discovered) == 1:
                    self.server_url = discovered[0]['url']
                    self.on_server_found()
                else:
                    # Multiple servers - let user choose
                    self.root.after(50, self._show_server_selection)
            else:
                self.discovering = False
                
        except Exception as e:
            print(f"[ERROR] Discovery error: {e}")
            self.discovering = False
    
    def on_server_found(self):
        """Called when server is discovered, show the login dialog"""
        self.discovering = False
        self.connected = True
        print(f"[INFO] Server discovered at: {self.server_url}")
        print("[DEBUG] Scheduling show_login() on main thread...")
        try:
            # Schedule with a small delay to ensure main thread event loop is responsive
            self.root.after(50, self._show_login_safe)
            print("[DEBUG] show_login() scheduled successfully")
        except Exception as e:
            print(f"[ERROR] Failed to schedule show_login(): {e}")
            import traceback
            traceback.print_exc()

    def _show_login_safe(self):
        """Safely show login dialog after server discovery"""
        try:
            print("[DEBUG] Showing login screen in root window")
            
            # Clear root window and show login UI directly in it
            for widget in self.root.winfo_children():
                widget.destroy()
            
            self.root.title("🔐 دخول النظام")
            self.root.geometry("450x400")
            self.root.resizable(False, False)
            
            # Center window on screen
            self.root.update_idletasks()
            x = (self.root.winfo_screenwidth() // 2) - (450 // 2)
            y = (self.root.winfo_screenheight() // 2) - (400 // 2)
            self.root.geometry(f"450x400+{x}+{y}")
            
            # --- Title/Header ---
            header_frame = tk.Frame(self.root, bg="#2c3e50", height=80)
            header_frame.pack(fill=tk.X)
            header_label = tk.Label(header_frame, text="🔐 نظام تسجيل الدخول", 
                                   font=("Arial", 18, "bold"), 
                                   bg="#2c3e50", fg="white")
            header_label.pack(pady=20)
            
            # --- Form Widgets ---
            main_frame = tk.Frame(self.root, bg="#f0f4f8", padx=30, pady=25)
            main_frame.pack(fill=tk.BOTH, expand=True)

            # Username
            username_label = tk.Label(main_frame, text="👤 المستخدم:", 
                                     font=("Arial", 12, "bold"), 
                                     bg="#f0f4f8", fg="#2c3e50")
            username_label.grid(row=0, column=0, sticky=tk.W, pady=(10, 5))
            username_entry = tk.Entry(main_frame, font=("Arial", 12), width=25, 
                                          relief=tk.FLAT, bd=2)
            username_entry.grid(row=0, column=1, sticky=tk.EW, pady=(10, 5), padx=(10, 0))
            username_entry.configure(highlightthickness=1, highlightcolor="#3498db", 
                                         highlightbackground="#bdc3c7")

            # Password
            password_label = tk.Label(main_frame, text="🔑 كلمة المرور:", 
                                     font=("Arial", 12, "bold"), 
                                     bg="#f0f4f8", fg="#2c3e50")
            password_label.grid(row=1, column=0, sticky=tk.W, pady=(15, 5))
            password_entry = tk.Entry(main_frame, font=("Arial", 12), width=25, show="•", 
                                          relief=tk.FLAT, bd=2)
            password_entry.grid(row=1, column=1, sticky=tk.EW, pady=(15, 5), padx=(10, 0))
            password_entry.configure(highlightthickness=1, highlightcolor="#3498db", 
                                         highlightbackground="#bdc3c7")

            # --- Buttons ---
            button_frame = tk.Frame(main_frame, bg="#f0f4f8")
            button_frame.grid(row=2, column=0, columnspan=2, pady=(30, 10), sticky=tk.EW)

            def on_login():
                username = username_entry.get().strip()
                password = password_entry.get().strip()
                if username and password:
                    self.authenticate_user(username, password)
                else:
                    messagebox.showerror("خطأ", "يرجى إدخال اسم المستخدم وكلمة المرور", parent=self.root)

            login_button = tk.Button(button_frame, text="✓ دخول", command=on_login, 
                                    width=12, font=("Arial", 11, "bold"),
                                    bg="#27ae60", fg="white", relief=tk.FLAT, 
                                    cursor="hand2", pady=8, padx=15)
            login_button.pack(side=tk.LEFT, padx=10)
            login_button.bind("<Enter>", lambda e: login_button.configure(bg="#229954"))
            login_button.bind("<Leave>", lambda e: login_button.configure(bg="#27ae60"))

            cancel_button = tk.Button(button_frame, text="✕ إلغاء", command=self.root.destroy, 
                                     width=12, font=("Arial", 11, "bold"),
                                     bg="#e74c3c", fg="white", relief=tk.FLAT, 
                                     cursor="hand2", pady=8, padx=15)
            cancel_button.pack(side=tk.LEFT, padx=10)
            cancel_button.bind("<Enter>", lambda e: cancel_button.configure(bg="#c0392b"))
            cancel_button.bind("<Leave>", lambda e: cancel_button.configure(bg="#e74c3c"))

            # Configure grid weights
            main_frame.columnconfigure(1, weight=1)

            # Focus and bindings
            username_entry.focus_set()
            self.root.bind('<Return>', lambda event: on_login())
            
            print("[DEBUG] Login screen displayed successfully")
            
        except Exception as e:
            print(f"[ERROR] Exception in _show_login_safe(): {e}")
            import traceback
            traceback.print_exc()
            messagebox.showerror("Error", f"Failed to show login dialog:\n{e}")
            self.root.destroy()

        

    
    def refresh_crm(self):
        if hasattr(self, 'crm_frame'):
            self.crm_frame.destroy()
        from crmtest import CrmFrame
        self.crm_frame = CrmFrame(self.crm_section, server_url=self.server_url)
        self.crm_frame.pack(fill="both", expand=True)

    def setup_attendance_tab(self):
        # Main container
        main_container = ttk.Frame(self.attendance_tab)
        main_container.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # === TOP: QUICK STATS WIDGET ===
        stats_frame = ttk.LabelFrame(main_container, text="📊 Live Stats", padding=10)
        stats_frame.pack(fill=tk.X, pady=(0, 5))
        
        stats_grid = ttk.Frame(stats_frame)
        stats_grid.pack(fill=tk.X)
        
        # Stats boxes
        self.stat_clocked_in = self._create_stat_box(stats_grid, "👥 Clocked In", "0/0", "blue", 0, 0)
        self.stat_on_break = self._create_stat_box(stats_grid, "☕ On Break", "0", "orange", 0, 1)
        self.stat_today_cost = self._create_stat_box(stats_grid, "💰 Today's Cost", "$0", "green", 0, 2)
        self.stat_this_month = self._create_stat_box(stats_grid, "📅 This Month", "0 hrs", "purple", 0, 3)
        
        # Auto-refresh button
        refresh_btn = ttk.Button(stats_frame, text="🔄 Refresh Stats", command=self.refresh_quick_stats)
        refresh_btn.pack(pady=(5, 0))
        
        # === MIDDLE: MAIN ATTENDANCE CONTROLS ===
        title_label = ttk.Label(main_container, text="الحضور و الانصراف⏰", font=("Arial", 16, "bold"))
        title_label.pack(pady=10)
        
        self.status_display = ttk.Label(main_container, text="رجاء اكتب كود الموظف", font=("Arial", 12), foreground="blue")
        self.status_display.pack(pady=5)
        
        code_frame = ttk.Frame(main_container)
        code_frame.pack(fill=tk.X, pady=5)
        ttk.Label(code_frame, text="كود الموظف:").pack(side=tk.LEFT, padx=5)
        self.code_entry = ttk.Entry(code_frame, width=20, font=("Arial", 12))
        self.code_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        self.code_entry.bind('<KeyRelease>', self.check_staff_status)
        self.code_entry.bind('<FocusOut>', self.check_staff_status)

        self.action_frame = ttk.Frame(main_container)
        self.action_frame.pack(pady=10)
        
        self.main_action_button = ttk.Button(self.action_frame, text="Clock In", command=self.main_action, state="disabled")
        self.main_action_button.pack(side=tk.LEFT, padx=5)
        
        self.break_button = ttk.Button(self.action_frame, text="Start Break", command=self.start_break, state="disabled")
        self.break_button.pack(side=tk.LEFT, padx=5)
        
        self.return_button = ttk.Button(self.action_frame, text="End Break", command=self.end_break, state="disabled")
        self.return_button.pack(side=tk.LEFT, padx=5)
        
        self.leave_button = ttk.Button(self.action_frame, text="Request Leave", command=self.request_leave, state="disabled")
        self.leave_button.pack(side=tk.LEFT, padx=5)
        
        self.attendance_status = ttk.Label(main_container, text="", foreground="green")
        self.attendance_status.pack(pady=10)

        self.override_button = ttk.Button(
            self.action_frame, 
            text="Override Offline Mode", 
            command=self.override_offline_mode,
            state="normal"
        )
        self.override_button.pack(side=tk.LEFT, padx=5)
        
        # === MYSTERY FEATURE 1: QUICK ACTIONS TOOLBAR ===
        quick_actions = ttk.LabelFrame(main_container, text="⚡ Quick Actions", padding=10)
        quick_actions.pack(fill=tk.X, pady=5)
        
        qa_grid = ttk.Frame(quick_actions)
        qa_grid.pack()
        
        ttk.Button(qa_grid, text="📤 Send WhatsApp Summary", 
                command=self.send_whatsapp_summary).grid(row=0, column=0, padx=3, pady=2, sticky='ew')
        ttk.Button(qa_grid, text="🎂 Check Birthdays", 
                command=self.check_birthdays).grid(row=0, column=1, padx=3, pady=2, sticky='ew')
        ttk.Button(qa_grid, text="📆 Monthly Calendar", 
                command=self.show_attendance_calendar).grid(row=0, column=2, padx=3, pady=2, sticky='ew')

        
        # === BOTTOM: RECENT ACTIVITY FEED ===
        activity_frame = ttk.LabelFrame(main_container, text="📋 Recent Activity", padding=10)
        activity_frame.pack(fill=tk.BOTH, expand=True, pady=5)
        
        # Activity list
        activity_container = ttk.Frame(activity_frame)
        activity_container.pack(fill=tk.BOTH, expand=True)
        
        self.activity_text = tk.Text(activity_container, height=10, wrap=tk.WORD, 
                                    font=("Arial", 9), state='disabled', bg="#f5f5f5")
        activity_scrollbar = ttk.Scrollbar(activity_container, orient=tk.VERTICAL, 
                                        command=self.activity_text.yview)
        self.activity_text.configure(yscrollcommand=activity_scrollbar.set)
        
        self.activity_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        activity_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Refresh activity button
        ttk.Button(activity_frame, text="🔄 Refresh Activity", 
                command=self.refresh_activity_feed).pack(pady=(5, 0))
        
        # CRM Section
        try:
            from crmtest import CrmFrame
            self.crm_frame = CrmFrame(main_container, server_url=self.server_url)
            self.crm_frame.pack(fill=tk.BOTH, expand=True, pady=10)
        except Exception as e:
            print(f"[WARNING] CRM module not available: {e}")
        
        # Start auto-refresh
        self.start_auto_refresh()

    def _create_stat_box(self, parent, title, value, color, row, col):
        """Helper to create a stat display box"""
        box = ttk.Frame(parent, relief=tk.RIDGE, borderwidth=2)
        box.grid(row=row, column=col, padx=5, pady=5, sticky='nsew')
        parent.grid_columnconfigure(col, weight=1)
        
        ttk.Label(box, text=title, font=("Arial", 9)).pack(pady=(5, 0))
        value_label = ttk.Label(box, text=value, font=("Arial", 14, "bold"), foreground=color)
        value_label.pack(pady=(0, 5))
        
        return value_label

    def start_auto_refresh(self):
        """Auto-refresh stats and activity every 30 seconds"""
        def refresh_loop():
            self.refresh_quick_stats()
            self.refresh_activity_feed()
            self.root.after(30000, refresh_loop)  # 30 seconds
        
        self.root.after(1000, refresh_loop)  # Start after 1 second
    
    def override_offline_mode(self):
        """Manually override offline mode if user is sure they're online"""
        if self.offline_mode:
            response = messagebox.askyesno(
                "Override Offline Mode", 
                "Are you sure you want to override offline mode? This should only be done if you're certain the server is accessible.",
                icon='warning'
            )
            if response:
                self._set_offline_mode(False)
                self.connection_status.config(
                    text="Offline mode overridden (manual)", 
                    foreground="orange"
                )

    def check_server_health(self):
        """Perform a more comprehensive health check on the server"""
        try:
            # Check basic server info
            response = requests.get(f"{self.server_url}/api/server_info", timeout=5)
            if response.status_code != 200:
                return False, f"Server returned status code: {response.status_code}"
            
            data = response.json()
            if not data.get('success'):
                return False, "Server returned success=False"
            
            # Check if database is accessible
            db_response = requests.post(
                f"{self.server_url}/api/get_staff", 
                json={"password": ""}, 
                timeout=5
            )
            if db_response.status_code != 200:
                return False, "Database check failed"
            
            return True, "Server is healthy"
        except Exception as e:
            return False, f"Health check failed: {str(e)}"




    def setup_admin_tab(self):
        """Setup admin panel with password login and sub-tabs based on permissions."""
        if not self.admin_tab:
            return
        
        # Title
        title_label = ttk.Label(self.admin_tab, text="Admin Panel", font=("Arial", 16, "bold"))
        title_label.pack(pady=10)
        
        # Password frame
        password_frame = ttk.LabelFrame(self.admin_tab, text="Admin Authentication", padding=10)
        password_frame.pack(fill=tk.X, pady=5, padx=10)
        
        # Current Password
        current_frame = ttk.Frame(password_frame)
        current_frame.pack(fill=tk.X, pady=2)
        ttk.Label(current_frame, text="Current Password:").pack(side=tk.LEFT, padx=5)
        self.password_entry = ttk.Entry(current_frame, width=20, show="*")
        self.password_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        
        login_button = ttk.Button(password_frame, text="Login", command=self.admin_login)
        login_button.pack(pady=5)
        
        self.admin_status = ttk.Label(self.admin_tab, text="Not logged in", foreground="red")
        self.admin_status.pack(pady=5)
        
        # Create admin notebook for sub-tabs
        self.admin_notebook = ttk.Notebook(self.admin_tab)
        self.admin_notebook.pack(fill=tk.BOTH, expand=True, pady=10)
        
        # Bind to notebook for lazy loading
        self.admin_notebook.bind("<<NotebookTabChanged>>", self.on_admin_tab_changed)
        
        # Special handling for root admin
        if self.current_user and self.current_user.get('priority') == 0:
            # Root admin gets all permissions automatically
            root_perms = {
                "tabs": ["attendance", "scanner", "qa", "product_manager"],
                "admin_tabs": ["attendance_data", "staff", "shifts", "holidays", "leave", 
                            "dashboard", "settings", "audit", "payroll", "notes", 
                            "barcodes", "categories", "users"]
            }
            self.current_user['permissions'] = root_perms

        # Create tab frames and add to notebook
        permissions = self.current_user.get('permissions', {})
        admin_tabs = permissions.get('admin_tabs', [])
        print(f"[DEBUG] Admin tabs for user: {admin_tabs}")

        # Attendance Data Tab
        if 'attendance' in admin_tabs:
            self.attendance_data_tab = ttk.Frame(self.admin_notebook)
            self.admin_notebook.add(self.attendance_data_tab, text="Attendance Data", state="disabled")
            
        # Staff Management Tab
        if 'staff' in admin_tabs:
            self.staff_management_tab = ttk.Frame(self.admin_notebook)
            self.admin_notebook.add(self.staff_management_tab, text="Staff", state="disabled")
            
        # Shifts Tab
        if 'shifts' in admin_tabs:
            self.shift_management_tab = ttk.Frame(self.admin_notebook)
            self.admin_notebook.add(self.shift_management_tab, text="Shifts", state="disabled")
            
        # Holidays Tab
        if 'holidays' in admin_tabs:
            self.holiday_management_tab = ttk.Frame(self.admin_notebook)
            self.admin_notebook.add(self.holiday_management_tab, text="Holidays", state="disabled")
            
        # Leave Requests Tab
        if 'leave' in admin_tabs:
            self.leave_management_tab = ttk.Frame(self.admin_notebook)
            self.admin_notebook.add(self.leave_management_tab, text="Leave Requests", state="disabled")
            
        # Dashboard Tab
        if 'dashboard' in admin_tabs:
            self.dashboard_tab = ttk.Frame(self.admin_notebook)
            self.admin_notebook.add(self.dashboard_tab, text="Dashboard", state="disabled")
            
        # Settings Tab
        if 'settings' in admin_tabs:
            self.settings_tab = ttk.Frame(self.admin_notebook)
            self.admin_notebook.add(self.settings_tab, text="Settings", state="disabled")
            
        # Audit Log Tab
        if 'audit' in admin_tabs:
            self.audit_log_tab = ttk.Frame(self.admin_notebook)
            self.admin_notebook.add(self.audit_log_tab, text="Audit Log", state="disabled")
            
        # Payroll & Report Tab
        if 'payroll' in admin_tabs or 'reports' in admin_tabs:
            self.detailed_report_tab = ttk.Frame(self.admin_notebook)
            self.admin_notebook.add(self.detailed_report_tab, text="Payroll & Reports", state="disabled")
            
        # Notes Export Tab
        if 'notes' in admin_tabs:
            self.notes_export_tab = ttk.Frame(self.admin_notebook)
            self.admin_notebook.add(self.notes_export_tab, text="Notes Export", state="disabled")
            
        # Product Categories Tab
        if 'categories' in admin_tabs or 'product_categories' in admin_tabs or 'products' in admin_tabs:
            self.category_manager_tab = ttk.Frame(self.admin_notebook)
            self.admin_notebook.add(self.category_manager_tab, text="Categories", state="disabled")
            self.category_widget = None  # Initialize to None
            if CategoryManagerWidget:
                try:
                    self.category_widget = CategoryManagerWidget(self.category_manager_tab, server_url=self.server_url)
                except Exception as e:
                    print(f"[ERROR] Failed to load CategoryManagerWidget: {e}")
                    ttk.Label(self.category_manager_tab, text=f"Error: {e}").pack(padx=20, pady=20)
            else:
                ttk.Label(self.category_manager_tab, text="CategoryManagerWidget not available").pack(padx=20, pady=20)
            
        # Barcodes Tab
        if 'barcodes' in admin_tabs:
            self.barcode_tab = ttk.Frame(self.admin_notebook)
            self.admin_notebook.add(self.barcode_tab, text="Barcodes", state="disabled")
            try:
                self.barcode_generator = BarcodeGeneratorTab(self.barcode_tab, self)
            except Exception as e:
                print(f"[ERROR] Failed to load BarcodeGeneratorTab: {e}")
                ttk.Label(self.barcode_tab, text=f"Error: {e}").pack(padx=20, pady=20)
                
        # Users & Permissions Tab
        if 'users' in admin_tabs:
            self.user_manager_tab = ttk.Frame(self.admin_notebook)
            self.admin_notebook.add(self.user_manager_tab, text="Users & Permissions", state="disabled")
            if UserManagerWidget:
                try:
                    UserManagerWidget(self.user_manager_tab, self.server_url, self.current_user)
                except Exception as e:
                    print(f"[ERROR] Failed to load UserManagerWidget: {e}")
                    ttk.Label(self.user_manager_tab, text=f"Error: {e}").pack(padx=20, pady=20)
        

    def on_admin_tab_changed(self, event):
        """Handle admin tab change events - lazy load tab content on first click"""
        try:
            selected = self.admin_notebook.select()
            if not selected:
                return
            
            tab_text = self.admin_notebook.tab(selected, "text")
            print(f"[DEBUG] Admin tab changed to: {tab_text}")
            
            # Get the tab widget
            tab_widget = self.admin_notebook.nametowidget(selected)
            
            # Check if tab already has content (has children)
            if tab_widget.winfo_children():
                print(f"[DEBUG] Tab '{tab_text}' already populated")
                return
            
            # Lazy load content based on tab name
            if tab_text == "Attendance Data":
                print("[DEBUG] Setting up Attendance Data tab...")
                self.setup_attendance_data_tab()
            elif tab_text == "Staff":
                print("[DEBUG] Setting up Staff tab...")
                self.setup_staff_management_tab()
            elif tab_text == "Shifts":
                print("[DEBUG] Setting up Shifts tab...")
                self.setup_shift_management_tab()
            elif tab_text == "Holidays":
                print("[DEBUG] Setting up Holidays tab...")
                self.setup_holiday_management_tab()
            elif tab_text == "Leave Requests":
                print("[DEBUG] Setting up Leave Requests tab...")
                self.setup_leave_management_tab()
            elif tab_text == "Dashboard":
                print("[DEBUG] Setting up Dashboard tab...")
                self.setup_dashboard_tab()
            elif tab_text == "Settings":
                print("[DEBUG] Setting up Settings tab...")
                self.setup_settings_tab()
            elif tab_text == "Categories":
                print("[DEBUG] Setting up Product Categories tab...")
                if not hasattr(self, 'category_widget') or self.category_widget is None:
                    if CategoryManagerWidget:
                        self.category_widget = CategoryManagerWidget(self.category_manager_tab, server_url=self.server_url)
            elif tab_text == "Audit Log":
                print("[DEBUG] Setting up Audit Log tab...")
                self.setup_audit_log_tab()
            elif tab_text == "Payroll & Reports":
                print("[DEBUG] Setting up Payroll & Reports tab...")
                self.setup_detailed_report_tab()
            elif tab_text == "Notes Export":
                print("[DEBUG] Setting up Notes Export tab...")
                self.setup_notes_export_tab()
            elif tab_text == "Barcodes":
                print("[DEBUG] Barcodes tab already initialized")
            elif tab_text == "Users & Permissions":
                print("[DEBUG] Users & Permissions tab already initialized")
                
        except Exception as e:
            print(f"[ERROR] Error loading admin tab: {e}")
            import traceback
            traceback.print_exc()
            
    def setup_notes_export_tab(self):
        """Setup notes export tab with notes data and export options."""
        if not self.notes_export_tab:
            return
        
        container = ttk.Frame(self.notes_export_tab, padding=10)
        container.pack(fill=tk.BOTH, expand=True)
        container.grid_rowconfigure(1, weight=1)
        container.grid_columnconfigure(0, weight=1)
        
        # Toolbar
        toolbar = ttk.Frame(container)
        toolbar.grid(row=0, column=0, sticky='ew', pady=4)
        
        # Staff selection
        ttk.Label(toolbar, text="Staff:").grid(row=0, column=0, padx=2)
        self.notes_staff_var = tk.StringVar()
        self.notes_staff_dropdown = ttk.Combobox(toolbar, textvariable=self.notes_staff_var, 
                                            width=15, state="readonly")
        self.notes_staff_dropdown.grid(row=0, column=1, padx=2)
        self.notes_staff_dropdown.set("All Staff")
        ttk.Button(toolbar, text="Refresh Staff", command=self.load_staff_list).grid(row=0, column=2, padx=2)
        
        # Date range selection
        ttk.Label(toolbar, text="From:").grid(row=0, column=3, padx=2)
        self.notes_start_date_var = tk.StringVar()
        self.notes_start_date_entry = ttk.Entry(toolbar, textvariable=self.notes_start_date_var, width=12)
        self.notes_start_date_entry.grid(row=0, column=4, padx=2)
        ttk.Button(toolbar, text="📅", command=self.pick_notes_start_date).grid(row=0, column=5, padx=2)
        
        ttk.Label(toolbar, text="To:").grid(row=0, column=6, padx=2)
        self.notes_end_date_var = tk.StringVar()
        self.notes_end_date_entry = ttk.Entry(toolbar, textvariable=self.notes_end_date_var, width=12)
        self.notes_end_date_entry.grid(row=0, column=7, padx=2)
        ttk.Button(toolbar, text="📅", command=self.pick_notes_end_date).grid(row=0, column=8, padx=2)
        
        # Buttons
        ttk.Button(toolbar, text="Refresh", command=self.load_notes_data).grid(row=0, column=9, padx=2)
        ttk.Button(toolbar, text="Export Notes", command=self.export_notes).grid(row=0, column=10, padx=2)
        
        # TreeView for notes
        tree_frame = ttk.Frame(container)
        tree_frame.grid(row=1, column=0, sticky='nsew', pady=4)
        
        cols = ('ID', 'Staff Code', 'Staff Name', 'Date', 'Clock Out', 'Notes')
        self.notes_tree = ttk.Treeview(tree_frame, columns=cols, show='headings')
        widths = (50, 100, 150, 100, 100, 400)
        for c, w in zip(cols, widths):
            self.notes_tree.heading(c, text=c)
            self.notes_tree.column(c, width=w, anchor='center' if c == 'ID' else 'w')
        
        vbar = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.notes_tree.yview)
        hbar = ttk.Scrollbar(tree_frame, orient=tk.HORIZONTAL, command=self.notes_tree.xview)
        self.notes_tree.configure(yscrollcommand=vbar.set, xscrollcommand=hbar.set)
        
        self.notes_tree.pack(side="left", fill="both", expand=True)
        vbar.pack(side="right", fill="y")
        hbar.pack(side="bottom", fill="x")
        
        # Status label
        self.notes_status = ttk.Label(container, text="Click Refresh to load notes", foreground="blue")
        self.notes_status.grid(row=2, column=0, sticky='w', pady=4)
        
        # Load staff list after a short delay
        

    def open_archive_folder(self):
        """Open the clock-out archive folder in file explorer"""
        try:
            if not self.server_url:
                self.archive_status.config(text="Not connected to server", foreground="red")
                return
            
            # Extract server IP from URL
            server_ip = self.server_url.replace('http://', '').replace('https://', '').split(':')[0]
            
            # Archive folder path (relative to server)
            if server_ip == '192.168.1.130' or server_ip == '127.0.0.1':
                # Local server - open directly
                archive_path = os.path.abspath('server_data/clockouts')
                
                if not os.path.exists(archive_path):
                    os.makedirs(archive_path, exist_ok=True)
                    self.archive_status.config(text="Archive folder created", foreground="green")
                
                # Open folder based on OS
                if os.name == 'nt':  # Windows
                    os.startfile(archive_path)
                elif os.name == 'posix':  # macOS/Linux
                    import subprocess
                    subprocess.Popen(['xdg-open', archive_path])
                
                self.archive_status.config(text=f"Opened: {archive_path}", foreground="green")
            else:
                # Remote server - show path info
                remote_path = f"\\\\{server_ip}\\server_data\\clockouts"
                self.archive_status.config(
                    text=f"Remote server archive:\n{remote_path}\n(Access via network share)", 
                    foreground="blue"
                )
                
                # Try to open network path on Windows
                if os.name == 'nt':
                    try:
                        os.startfile(remote_path)
                    except:
                        messagebox.showinfo(
                            "Remote Archive", 
                            f"Archive folder on server:\n{remote_path}\n\nMap network drive to access."
                        )
        
        except Exception as e:
            self.archive_status.config(text=f"Error: {str(e)}", foreground="red")
            messagebox.showerror("Error", f"Could not open archive folder:\n{str(e)}")
        
    def load_staff_list(self):
        """Load staff list for all dropdowns that need it"""
        try:
            pw = getattr(self, 'password_entry', None)
            if not pw or not pw.get():
                return
                
            response = requests.post(f"{self.server_url}/api/get_staff",
                                    json={"password": pw.get().strip()}, timeout=5)
            data = response.json()
            
            if data.get('success'):
                staff_list = ["All Staff"] + [f"{s['staff_code']} - {s['name']}" for s in data.get('data', [])]
                
                # Update Notes Export dropdown
                if hasattr(self, 'notes_staff_dropdown'):
                    self.notes_staff_dropdown['values'] = staff_list
                
                # Update Payroll & Attendance dropdown
                if hasattr(self, 'payroll_staff_dropdown'):
                    self.payroll_staff_dropdown['values'] = staff_list
                
                # Update staff management tab display
                self.update_staff_management_display(data.get('data', []))
                
                # Update status if available
                if hasattr(self, 'notes_status'):
                    self.notes_status.config(text=f"Loaded {len(staff_list)-1} staff members", foreground="green")
                if hasattr(self, 'payroll_status'):
                    self.payroll_status.config(text=f"Loaded {len(staff_list)-1} staff members", foreground="green")
                    
            else:
                error_msg = data.get('message', 'Unknown error')
                if hasattr(self, 'notes_status'):
                    self.notes_status.config(text=f"Failed to load staff: {error_msg}", foreground="red")
                if hasattr(self, 'payroll_status'):
                    self.payroll_status.config(text=f"Failed to load staff: {error_msg}", foreground="red")
                    
        except Exception as e:
            error_msg = str(e)
            if hasattr(self, 'notes_status'):
                self.notes_status.config(text=f"Error loading staff: {error_msg}", foreground="red")
            if hasattr(self, 'payroll_status'):
                self.payroll_status.config(text=f"Error loading staff: {error_msg}", foreground="red")

    def pick_notes_start_date(self):
        top = tk.Toplevel(self.root)
        top.title("Select Start Date")
        top.geometry("300x250")
        
        cal = DateEntry(top, width=12, background='darkblue', foreground='darkgreen', borderwidth=2)
        cal.pack(padx=20, pady=20)
        
        def set_date():
            selected_date = cal.get_date().strftime('%Y-%m-%d')
            self.notes_start_date_var.set(selected_date)
            top.destroy()
        
        button_frame = ttk.Frame(top)
        button_frame.pack(pady=10)
        ttk.Button(button_frame, text="OK", command=set_date).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Cancel", command=top.destroy).pack(side=tk.LEFT, padx=5)

    def pick_notes_end_date(self):
        top = tk.Toplevel(self.root)
        top.title("Select End Date")
        top.geometry("300x250")
        
        cal = DateEntry(top, width=12, background='darkblue', foreground='darkgreen', borderwidth=2)
        cal.pack(padx=20, pady=20)
        
        def set_date():
            selected_date = cal.get_date().strftime('%Y-%m-%d')
            self.notes_end_date_var.set(selected_date)
            top.destroy()
        
        button_frame = ttk.Frame(top)
        button_frame.pack(pady=10)
        ttk.Button(button_frame, text="OK", command=set_date).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Cancel", command=top.destroy).pack(side=tk.LEFT, padx=5)
    
    def pick_notes_date(self):
        top = tk.Toplevel(self.root)
        top.title("Select Date")
        top.geometry("300x250")
        
        cal = DateEntry(top, width=12, background='darkblue', foreground='darkgreen', borderwidth=2)
        cal.pack(padx=20, pady=20)
        
        def set_date():
            selected_date = cal.get_date().strftime('%Y-%m-%d')
            self.notes_date_var.set(selected_date)
            top.destroy()
            self.load_notes_data()
        
        def clear_date():
            self.notes_date_var.set("")
            top.destroy()
            self.load_notes_data()
        
        button_frame = ttk.Frame(top)
        button_frame.pack(pady=10)
        ttk.Button(button_frame, text="OK", command=set_date).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Clear", command=clear_date).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Cancel", command=top.destroy).pack(side=tk.LEFT, padx=5)

    def load_notes_data(self):
        pw = getattr(self, 'password_entry', None)
        if not pw or not pw.get():
            self.notes_status.config(text="Admin login required", foreground="red")
            return
        
        try:
            response = requests.post(f"{self.server_url}/api/get_attendance",
                                    json={"password": pw.get().strip()}, timeout=10)
            response.raise_for_status()
            resp_data = response.json()
            
            if not resp_data.get('success'):
                raise ValueError(resp_data.get('message', 'Server returned success=False'))
            
            records = resp_data.get('data', [])
            
            # Clear existing items
            for i in self.notes_tree.get_children():
                self.notes_tree.delete(i)
            
            # Get filter values with proper None handling
            staff_filter = self.notes_staff_var.get() or "All Staff"
            start_date = (self.notes_start_date_var.get() or "").strip()
            end_date = (self.notes_end_date_var.get() or "").strip()
            
            # Extract staff code if specific staff selected
            selected_staff_code = None
            if staff_filter != "All Staff":
                try:
                    selected_staff_code = staff_filter.split(' - ')[0]
                except (IndexError, AttributeError):
                    selected_staff_code = staff_filter
            
            # Filter for records with notes and clocked out
            count = 0
            
            for rec in records:
                # Get notes with proper None handling
                notes = rec.get('notes')
                if not notes or not isinstance(notes, str):
                    continue  # Skip records without valid notes
                    
                notes = notes.strip()
                if not notes:
                    continue  # Skip records with empty notes
                    
                clock_in_str = rec.get('clock_in', '')
                clock_out_str = rec.get('clock_out', '')
                
                # Only include clocked out records
                if not clock_out_str or clock_out_str.lower() in ['active', 'on_break']:
                    continue
                    
                try:
                    clock_in_dt = datetime.fromisoformat(clock_in_str)
                    record_date = clock_in_dt.strftime('%Y-%m-%d')
                    
                    # Apply date filters
                    if start_date and record_date < start_date:
                        continue
                    if end_date and record_date > end_date:
                        continue
                    
                    # Apply staff filter
                    if selected_staff_code and rec.get('staff_code', '') != selected_staff_code:
                        continue
                    
                    clock_out_dt = datetime.fromisoformat(clock_out_str)
                    clock_out_time = clock_out_dt.strftime('%H:%M:%S')
                    
                    # Add to tree
                    self.notes_tree.insert('', 'end', values=(
                        rec.get('id', ''),
                        rec.get('staff_code', ''),
                        rec.get('name', ''),
                        record_date,
                        clock_out_time,
                        notes
                    ))
                    count += 1
                except (ValueError, TypeError):
                    continue
            
            self.notes_status.config(text=f"Loaded {count} notes", foreground="green")
        
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Connection Error", f"Failed to connect to server: {e}")
            self.notes_status.config(text="Connection failed", foreground="red")
        except Exception as e:
            messagebox.showerror("Error", f"An unexpected error occurred: {e}")
            self.notes_status.config(text="Load failed", foreground="red")

    def save_whatsapp_setting(self):
        pw = self.password_entry.get().strip()
        if not pw:
            messagebox.showerror("Error", "Admin password required")
            return
        
        group_name = self.wa_group_var.get().strip()
        
        try:
            # We use a generic 'save_setting' endpoint (we need to add this to server.py)
            # OR we reuse the admin_settings table via a new endpoint
            response = requests.post(
                f"{self.server_url}/api/save_setting",
                json={
                    "password": pw,
                    "key": "whatsapp_group_name",
                    "value": group_name
                },
                timeout=5
            )
            if response.json().get('success'):
                self.whatsapp_group_name = group_name # Cache it locally
                messagebox.showinfo("Success", "WhatsApp Group Saved")
            else:
                messagebox.showerror("Error", "Failed to save")
        except Exception as e:
             messagebox.showerror("Error", str(e))

    def load_whatsapp_setting(self):
        # Helper to load setting without password (if server allows) 
        # OR requires user to be logged in as admin to see it. 
        # For automation, we cache it.
        try:
            # We'll use a public endpoint to get this specific config or require admin login
            # Here assumes we added 'get_public_settings' or similar
            # For simplicity, let's fetch it via a new endpoint
            response = requests.get(f"{self.server_url}/api/get_wa_group", timeout=5)
            if response.status_code == 200:
                data = response.json()
                group_name = data.get('group_name', '')
                self.whatsapp_group_name = group_name
                self.wa_group_var.set(group_name)
        except:
            self.whatsapp_group_name = ""

    def export_notes(self):
        if not hasattr(self, 'notes_tree'):
            return
            
        items = self.notes_tree.get_children()
        if not items:
            messagebox.showwarning("No Data", "No notes to export.")
            return
        
        # Get filter values for filename with proper None handling
        staff_filter = self.notes_staff_var.get() or "All Staff"
        start_date = (self.notes_start_date_var.get() or "").strip() or "all"
        end_date = (self.notes_end_date_var.get() or "").strip() or "all"
        
        # Generate filename with filters
        staff_name = "all_staff"
        if staff_filter != "All Staff":
            try:
                staff_name = staff_filter.split(' - ')[0]
            except (IndexError, AttributeError):
                staff_name = staff_filter.replace(" ", "_")
        
        filename = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel files", "*.xlsx"), ("All files", "*.*")],
            initialfile=f"notes_export_{staff_name}_{start_date}_to_{end_date}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        )
        
        if not filename:
            return
        
        # Prepare data with proper None handling
        data = []
        for item in items:
            values = self.notes_tree.item(item, 'values')
            if len(values) >= 6:  # Make sure we have all expected values
                data.append({
                    'ID': values[0] or '',
                    'Staff Code': values[1] or '',
                    'Name': values[2] or '',
                    'Date': values[3] or '',
                    'Clock Out': values[4] or '',
                    'Notes': values[5] or ''
                })
        
        # Create DataFrame and save
        df = pd.DataFrame(data)
        try:
            df.to_excel(filename, index=False)
            self.notes_status.config(text=f"Exported to {filename}", foreground="green")
            messagebox.showinfo("Export Complete", f"Notes exported to {filename}")
        except Exception as e:
            messagebox.showerror("Export Failed", f"Failed to export notes: {str(e)}")
        

        def setup_crm_admin_tab(self):
        
            self.canvas = tk.Canvas(self.crm_admin_tab)
            scrollbar = ttk.Scrollbar(self.crm_admin_tab, orient="vertical", command=self.canvas.yview)
            scrollable_frame = ttk.Frame(self.canvas)
            
            scrollable_frame.bind(
                "<Configure>",
                lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
            )
            
            self.canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
            self.canvas.configure(yscrollcommand=scrollbar.set)
            
            def on_mousewheel(event):
                self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
            
            self.canvas.bind("<MouseWheel>", on_mousewheel)
            self.root.bind("<MouseWheel>", on_mousewheel)
            
            self.canvas.pack(side="left", fill="both", expand=True)
            scrollbar.pack(side="right", fill="y")
            
            
            
            construction_frame = ttk.Frame(scrollable_frame)
            construction_frame.pack(fill=tk.BOTH, expand=True, pady=20)
            
            
            arabic_label = tk.Label(
                construction_frame, 
                text="الشاشه تحت الانشاء", 
                font=("Arial", 36, "bold"), 
                fg="red",
                pady=20
            )
            arabic_label.pack(pady=10)
            
            
            english_label = tk.Label(
                construction_frame, 
                text="WINDOW UNDER CONSTRUCTION", 
                font=("Arial", 24, "bold"), 
                fg="red",
                pady=20
            )
            english_label.pack(pady=10)
            
            
            toolbar = ttk.Frame(scrollable_frame)
            toolbar.pack(fill=tk.X, pady=4)
            
            
            add_button = ttk.Button(toolbar, text="Add Lead", command=self.crm_add_lead, state="disabled")
            add_button.pack(side=tk.LEFT, padx=2)
            
            edit_button = ttk.Button(toolbar, text="Edit Lead", command=self.crm_edit_lead, state="disabled")
            edit_button.pack(side=tk.LEFT, padx=2)
            
            delete_button = ttk.Button(toolbar, text="Delete Lead", command=self.crm_delete_lead, state="disabled")
            delete_button.pack(side=tk.LEFT, padx=2)
            
            target_button = ttk.Button(toolbar, text="Change Target", command=self.crm_change_target, state="disabled")
            target_button.pack(side=tk.LEFT, padx=2)
            
            refresh_button = ttk.Button(toolbar, text="Refresh", command=self.crm_refresh_leads, state="disabled")
            refresh_button.pack(side=tk.LEFT, padx=2)
            
            
            tree_frame = ttk.Frame(scrollable_frame)
            tree_frame.pack(fill=tk.BOTH, expand=True, pady=4)
            
            cols = ('ID', 'Name', 'Phone', 'Status', 'Target', 'Assigned', 'Notes', 'Created')
            self.crm_tree = ttk.Treeview(tree_frame, columns=cols, show='headings', selectmode='browse')
            for c, w in zip(cols, (50, 150, 110, 80, 100, 100, 200, 130)):
                self.crm_tree.heading(c, text=c)
                self.crm_tree.column(c, width=w, anchor='w')

            vbar = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.crm_tree.yview)
            hbar = ttk.Scrollbar(tree_frame, orient=tk.HORIZONTAL, command=self.crm_tree.xview)
            self.crm_tree.configure(yscrollcommand=vbar.set, xscrollcommand=hbar.set)

            self.crm_tree.pack(side="left", fill="both", expand=True)
            vbar.pack(side="right", fill="y")
            hbar.pack(side="bottom", fill="x")
            
            
            def disable_treeview_events(event):
                return "break"
            
            self.crm_tree.bind("<Button-1>", disable_treeview_events)
            self.crm_tree.bind("<Double-Button-1>", disable_treeview_events)
            self.crm_tree.bind("<Key>", disable_treeview_events)
            
            
            self.crm_status = ttk.Label(scrollable_frame, text="This section is under development", foreground="red")
            self.crm_status.pack(pady=4)
            
            
            # Removed duplicate binding as it was likely a leftover
            # If needed, it can be kept with self.canvas
            
            def on_tab_change(event):
                try:
                    selected = self.admin_notebook.select()
                    if not selected:
                        return
                    tab_text = self.admin_notebook.tab(selected, "text")
                    if tab_text == "CRM Admin":
                        pass
                except tk.TclError:
                    pass  

            self.admin_notebook.bind("<<NotebookTabChanged>>", on_tab_change)
        
        
    def setup_attendance_data_tab(self):
        """Setup attendance data tab with treeview and controls."""
        if not self.attendance_data_tab:
            return
        
        container = ttk.Frame(self.attendance_data_tab, padding=10)
        container.pack(fill=tk.BOTH, expand=True)
        container.grid_rowconfigure(1, weight=1)
        container.grid_columnconfigure(0, weight=1)

        
        toolbar = ttk.Frame(container)
        toolbar.grid(row=0, column=0, sticky='ew', pady=4)
        toolbar.grid_columnconfigure(0, weight=1)

        
        ttk.Label(toolbar, text="Search:").grid(row=0, column=0, padx=2, sticky='w')
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(toolbar, textvariable=self.search_var, width=25)
        search_entry.grid(row=0, column=1, padx=2, sticky='w')
        search_entry.bind('<KeyRelease>', lambda e: self.filter_attendance())

        
        ttk.Label(toolbar, text="Date:").grid(row=0, column=2, padx=2)
        self.date_filter_var = tk.StringVar()
        date_entry = ttk.Entry(toolbar, textvariable=self.date_filter_var, width=12)
        date_entry.grid(row=0, column=3, padx=2)
        ttk.Button(toolbar, text="Calendar", command=self.pick_filter_date).grid(row=0, column=4, padx=2)

        
        ttk.Button(toolbar, text="Refresh", command=self.load_attendance_data).grid(row=0, column=5, padx=2)
        ttk.Button(toolbar, text="Export Excel", command=self.export_attendance_excel).grid(row=0, column=6, padx=2, sticky='e')

        
        tree_frame = ttk.Frame(container)
        tree_frame.grid(row=1, column=0, sticky='nsew', pady=4)
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)

        cols = ('ID', 'Staff Code', 'Name', 'Date', 'Clock In', 'Clock Out', 'Hours', 'Notes')
        self.att_tree = ttk.Treeview(tree_frame, columns=cols, show='headings', selectmode='browse')
        widths = (50, 100, 150, 100, 100, 100, 80, 300)
        for c, w in zip(cols, widths):
            self.att_tree.heading(c, text=c)
            self.att_tree.column(c, width=w, anchor='center' if c in ('ID','Hours') else 'w')

        vbar = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.att_tree.yview)
        hbar = ttk.Scrollbar(tree_frame, orient=tk.HORIZONTAL, command=self.att_tree.xview)
        self.att_tree.configure(yscrollcommand=vbar.set, xscrollcommand=hbar.set)

        self.att_tree.grid(row=0, column=0, sticky='nsew')
        vbar.grid(row=0, column=1, sticky='ns')
        hbar.grid(row=1, column=0, sticky='ew')

        
        self.att_tree.bind('<Double-1>', self.edit_attendance_record)

        
        self.att_status = ttk.Label(container, text="Loading...", foreground="blue")
        self.att_status.grid(row=2, column=0, sticky='w', pady=4)

        
        self.root.after(500, self.load_attendance_data)
    
        
    
    def update_valid_codes_loop(self):
        """Cache staff codes so background listener knows what is valid"""
        if self.server_url:
            try:
                # We need a password to fetch staff, but for scanning security 
                # we just need the codes. If you have a public endpoint use that.
                # Assuming we use the cached list from refresh_staff logic or similar.
                # For now, we will try to fetch if we have a password, 
                # OR we rely on the user having logged in at least once.
                pass 
                # Ideally, create a server endpoint /api/get_all_staff_codes that is public
                # For now, let's rely on self.all_staff_data if populated
            except:
                pass
        self.root.after(30000, self.update_valid_codes_loop)

    def on_global_key_press(self, event):
        """
        Listens for keystrokes globally. 
        Barcode scanners usually type fast and end with 'Enter'.
        """
        if event.name == 'enter':
            # Check if buffer matches a staff code format (e.g., alphanumeric)
            potential_code = self.key_buffer.strip()
            self.key_buffer = "" # Reset buffer
            
            if potential_code:
                # Validate code format (customize this regex or logic)
                # Here we assume if it's alphanumeric and > 2 chars, try it.
                if len(potential_code) > 2 and potential_code.isalnum():
                    # Schedule UI update on main thread
                    self.root.after(0, lambda: self.handle_background_scan(potential_code))
        elif len(event.name) == 1:
            self.key_buffer += event.name
        else:
            # If special keys (ctrl, alt, etc) are pressed, clear buffer to prevent errors
            if event.name not in ['shift', 'caps lock']: 
                self.key_buffer = ""

    def handle_background_scan(self, scanned_code):
        """Bring app to front and process the code"""
        
        # 1. Bring window to front
        self.root.deiconify()
        self.root.state('zoomed')
        self.root.lift()
        self.root.focus_force()
        
        # 2. Switch to Attendance Tab
        self.notebook.select(self.attendance_tab)
        
        # 3. Fill Entry
        self.code_entry.delete(0, tk.END)
        self.code_entry.insert(0, scanned_code)
        
        # 4. Trigger Validation
        self.check_staff_status()
        
        # 5. Optional: Auto-click action if valid
        # We wait a split second for validation to finish
        self.root.after(500, self.attempt_auto_action)

    def attempt_auto_action(self):
        """Automatically click the primary action button if status is valid"""
        # Check if the Main Action button (Clock In / Clock Out) is active
        if str(self.main_action_button['state']) == 'normal':
            self.main_action()
            

    def pick_filter_date(self):
        
        top = tk.Toplevel(self.root)
        top.title("Select Date")
        top.geometry("300x250")
        
        cal = DateEntry(top, width=12, background='darkblue', foreground='darkgreen', borderwidth=2)
        cal.pack(padx=20, pady=20)

        def set_date():
            selected_date = cal.get_date().strftime('%Y-%m-%d')
            self.date_filter_var.set(selected_date)
            top.destroy()
            self.filter_attendance()

        def clear_date():
            self.date_filter_var.set("")
            top.destroy()
            self.filter_attendance()

        button_frame = ttk.Frame(top)
        button_frame.pack(pady=10)
        ttk.Button(button_frame, text="OK", command=set_date).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Clear", command=clear_date).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Cancel", command=top.destroy).pack(side=tk.LEFT, padx=5)

    def load_attendance_data(self):
        
        pw = getattr(self, 'password_entry', None)
        if not pw or not pw.get():
            self.att_status.config(text="Admin login required", foreground="red")
            return

        try:
            response = requests.post(f"{self.server_url}/api/get_attendance",
                                    json={"password": pw.get().strip()}, timeout=10)
            response.raise_for_status()  
            resp_data = response.json()

            if not resp_data.get('success'):
                raise ValueError(resp_data.get('message', 'Server returned success=False'))

            
            
            self.attendance_records = resp_data.get('data', [])
            
            if not self.attendance_records:
                self.att_status.config(text="No attendance records found", foreground="orange")
            else:
                self.att_status.config(text=f"{len(self.attendance_records)} records loaded", foreground="green")

            self.filter_attendance()

        except requests.exceptions.RequestException as e:
            messagebox.showerror("Connection Error", f"Failed to connect to server: {e}")
            self.att_status.config(text="Connection failed", foreground="red")
        except ValueError as e: 
            messagebox.showerror("Server Error", f"Failed to load data: {e}")
            self.att_status.config(text="Server error", foreground="red")
        except Exception as e:
            messagebox.showerror("Error", f"An unexpected error occurred: {e}")
            self.att_status.config(text="Load failed", foreground="red")

    def filter_attendance(self):
        # Clear existing items
        for i in self.att_tree.get_children():
            self.att_tree.delete(i)
        
        # Check if we have records
        if not hasattr(self, 'attendance_records') or not self.attendance_records:
            self.att_status.config(text="No records to display", foreground="orange")
            return

        search = self.search_var.get().lower()
        date_filter = self.date_filter_var.get().strip()

        # Process and display records
        for rec in self.attendance_records:
            # Get staff code directly from the record
            staff_code = rec.get('staff_code', '')
            name = rec.get('name', '')
            
            # Skip if staff code is empty
            if not staff_code:
                continue
                
            # Apply filters
            if search and search not in staff_code.lower() and search not in name.lower():
                continue
                
            # Process clock in/out times
            clock_in_str = rec.get('clock_in', '')
            clock_out_str = rec.get('clock_out', '')
            
            # Skip records without proper clock in
            if not clock_in_str or clock_in_str.lower() in ['active', 'on_break']:
                continue
                
            try:
                clock_in_dt = datetime.fromisoformat(clock_in_str)
                record_date = clock_in_dt.strftime('%Y-%m-%d')
                clock_in_time = clock_in_dt.strftime('%H:%M:%S')
                
                # Apply date filter
                if date_filter and record_date != date_filter:
                    continue
                    
                # Process clock out
                clock_out_time = ''
                hours = 0.0
                
                if clock_out_str and clock_out_str.lower() not in ['active', 'on_break']:
                    try:
                        clock_out_dt = datetime.fromisoformat(clock_out_str)
                        clock_out_time = clock_out_dt.strftime('%H:%M:%S')
                        hours = round((clock_out_dt - clock_in_dt).total_seconds() / 3600, 2)
                    except (ValueError, TypeError):
                        pass 
                
                # Get notes
                notes_value = rec.get('notes', '')
                notes_display = notes_value[:50] + ('...' if len(notes_value) > 50 else '')
                
                # Insert into tree with the original staff code
                self.att_tree.insert('', 'end', values=(
                    rec.get('id'),
                    staff_code,  # Use the original staff code directly
                    name,
                    record_date,
                    clock_in_time,
                    clock_out_time,
                    f"{hours:.2f}",
                    notes_display
                ))
            except (ValueError, TypeError) as e:
                # Skip records with invalid dates
                continue

    def edit_attendance_record(self, event=None):
        item = self.att_tree.selection()
        if not item:
            return
        values = self.att_tree.item(item, 'values')
        rec_id = values[0]

        
        rec = next((r for r in self.attendance_records if r.get('id') == int(rec_id)), None)
        if not rec:
            return

        
        dlg = AttendanceEditDialog(self.root, [
            rec.get('id'), rec.get('staff_code'), rec.get('name'),
            rec.get('date'), rec.get('clock_in'), rec.get('clock_out')
        ])
        self.root.wait_window(dlg)

        if dlg.result:
            payload = {
                "password": getattr(self, 'password_entry', None).get() if hasattr(self, 'password_entry') else "",
                "record_id": rec.get('id'),
                "clock_in": dlg.result['clock_in'],
                "clock_out": dlg.result['clock_out']
            }
            try:
                r = requests.post(f"{self.server_url}/api/edit_attendance", json=payload, timeout=8)
                resp = r.json()
                if resp.get('success'):
                    self.load_attendance_data()
                else:
                    messagebox.showerror("Error", resp.get('message'))
            except Exception as e:
                messagebox.showerror("Error", f"Update failed: {e}")

    def export_attendance_excel(self):
        if not hasattr(self, 'attendance_records') or not self.attendance_records:
            messagebox.showwarning("No Data", "No attendance records to export.")
            return

        search = self.search_var.get().lower()
        date_filter = self.date_filter_var.get().strip()
        data_to_export = []
        
        for rec in self.attendance_records:
            clock_in_dt = datetime.fromisoformat(rec.get('clock_in'))
            record_date = clock_in_dt.strftime('%Y-%m-%d')

            if search and search not in rec.get('staff_code','').lower() and search not in rec.get('name','').lower():
                continue
            if date_filter and record_date != date_filter:
                continue
            
            
            clock_out_str = rec.get('clock_out', '')
            if clock_out_str == 'Active' or clock_out_str.lower() == 'active':
                clock_out_time = 'N/A'
                hours_worked = 0
            else:
                try:
                    clock_out_dt = datetime.fromisoformat(clock_out_str)
                    clock_out_time = clock_out_dt.strftime('%H:%M:%S')
                    hours_worked = round((clock_out_dt - clock_in_dt).total_seconds() / 3600, 2)
                except (ValueError, TypeError):
                    clock_out_time = 'N/A'
                    hours_worked = 0
            
            data_to_export.append({
                'ID': rec.get('id'),
                'Staff Code': rec.get('staff_code'),
                'Name': rec.get('name'),
                'Date': record_date,
                'Clock In': clock_in_dt.strftime('%H:%M:%S'),
                'Clock Out': clock_out_time,
                'Hours Worked': hours_worked,
                'Notes': rec.get('notes', '')
            })

        if not data_to_export:
            messagebox.showwarning("No Data", "No records match the current filters to export.")
            return

        file_path = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel files", "*.xlsx"), ("All files", "*.*")],
            title="Save attendance data as...",
            initialfile=f"attendance_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        )

        if not file_path:
            return

        try:
            df = pd.DataFrame(data_to_export)

            with pd.ExcelWriter(file_path, engine='xlsxwriter') as writer:
                df.to_excel(writer, sheet_name='Attendance', index=False)
                
                workbook = writer.book
                worksheet = writer.sheets['Attendance']
                
                header_format = workbook.add_format({
                    'bold': True,
                    'text_wrap': True,
                    'valign': 'top',
                    'fg_color': '#D7E4BC',
                    'border': 1
                })
                
                for col_num, value in enumerate(df.columns.values):
                    worksheet.write(0, col_num, value, header_format)
                
                for i, col in enumerate(df.columns):
                    max_len = max(
                        df[col].astype(str).map(len).max(),
                        len(str(col))
                    )
                    worksheet.set_column(i, i, min(max_len + 2, 50))
            
            messagebox.showinfo("Export Successful", f"Data exported successfully to:\n{file_path}")

        except Exception as e:
            messagebox.showerror("Export Failed", f"An error occurred while exporting:\n{e}")


    def refresh_staff(self):
        """Refresh staff list with all new fields"""
        try:
            pw = getattr(self, 'password_entry', None)
            if not pw or not pw.get():
                messagebox.showerror("Error", "Please login with admin password first")
                return
                
            response = requests.post(f"{self.server_url}/api/get_staff",
                                    json={"password": pw.get().strip()}, timeout=5)
            data = response.json()
            
            if data.get('success'):
                self.all_staff_data = data.get('data', [])
                self.display_staff_data(self.all_staff_data)
                self.staff_status.config(text=f"Loaded {len(self.all_staff_data)} staff members", foreground="green")
            else:
                error_msg = data.get('message', 'Unknown error')
                self.staff_status.config(text=f"Failed to load staff: {error_msg}", foreground="red")
                
        except Exception as e:
            error_msg = str(e)
            self.staff_status.config(text=f"Error loading staff: {error_msg}", foreground="red")

    def display_staff_data(self, staff_list):
        """Display staff data in tree"""
        for item in self.staff_tree.get_children():
            self.staff_tree.delete(item)
        
        for staff in staff_list:
            self.staff_tree.insert('', 'end', values=(
                staff.get('staff_code', ''),
                staff.get('name', ''),
                staff.get('phone', ''),
                staff.get('residence', ''),
                staff.get('email', ''),
                staff.get('hourly_rate', 0),
                staff.get('shift_name', 'No Shift')
            ))

    def filter_staff(self):
        """Filter staff based on search term"""
        search_term = self.staff_search_var.get().lower()
        
        if not search_term:
            self.display_staff_data(self.all_staff_data)
            return
        
        filtered = [
            staff for staff in self.all_staff_data
            if search_term in staff.get('staff_code', '').lower()
            or search_term in staff.get('name', '').lower()
            or search_term in staff.get('phone', '').lower()
            or search_term in staff.get('residence', '').lower()
            or search_term in staff.get('email', '').lower()
        ]
        
        self.display_staff_data(filtered)
        self.staff_status.config(text=f"Showing {len(filtered)} of {len(self.all_staff_data)} staff", foreground="blue")

    def setup_staff_management_tab(self):
        """Setup staff management tab with staff list and controls."""
        if not self.staff_management_tab:
            return
        
        container = ttk.Frame(self.staff_management_tab, padding=10)
        container.pack(fill=tk.BOTH, expand=True)
        container.grid_rowconfigure(2, weight=1)
        container.grid_columnconfigure(0, weight=1)
        
        # Toolbar
        toolbar = ttk.Frame(container)
        toolbar.grid(row=0, column=0, sticky='ew', pady=4)
        
        ttk.Button(toolbar, text="Add Staff", command=self.add_staff).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Edit Staff", command=self.update_staff).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Delete Staff", command=self.delete_staff).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Refresh", command=self.refresh_staff).pack(side=tk.LEFT, padx=2)
        
        # Search bar
        ttk.Label(toolbar, text="Search:").pack(side=tk.LEFT, padx=(20, 5))
        self.staff_search_var = tk.StringVar()
        search_entry = ttk.Entry(toolbar, textvariable=self.staff_search_var, width=20)
        search_entry.pack(side=tk.LEFT, padx=2)
        search_entry.bind('<KeyRelease>', lambda e: self.filter_staff())
        
        # TreeView
        tree_frame = ttk.Frame(container)
        tree_frame.grid(row=2, column=0, sticky='nsew', pady=4)
        
        columns = ('code', 'name', 'phone', 'residence', 'email', 'rate', 'shift')
        self.staff_tree = ttk.Treeview(tree_frame, columns=columns, show='headings')
        
        self.staff_tree.heading('code', text='Code')
        self.staff_tree.heading('name', text='Name')
        self.staff_tree.heading('phone', text='Phone')
        self.staff_tree.heading('residence', text='Residence')
        self.staff_tree.heading('email', text='Email')
        self.staff_tree.heading('rate', text='Rate')
        self.staff_tree.heading('shift', text='Shift')
        
        self.staff_tree.column('code', width=80)
        self.staff_tree.column('name', width=150)
        self.staff_tree.column('phone', width=120)
        self.staff_tree.column('residence', width=120)
        self.staff_tree.column('email', width=180)
        self.staff_tree.column('rate', width=60)
        self.staff_tree.column('shift', width=100)
        
        vbar = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.staff_tree.yview)
        hbar = ttk.Scrollbar(tree_frame, orient=tk.HORIZONTAL, command=self.staff_tree.xview)
        self.staff_tree.configure(yscrollcommand=vbar.set, xscrollcommand=hbar.set)
        
        self.staff_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vbar.pack(side=tk.RIGHT, fill=tk.Y)
        hbar.pack(side=tk.BOTTOM, fill=tk.X)
        
        # Status label
        self.staff_status = ttk.Label(container, text="Click Refresh to load staff", foreground="blue")
        self.staff_status.grid(row=3, column=0, sticky='w', pady=4)
        
        # Store all staff data for filtering
        self.all_staff_data = []
        
        

    
    def setup_shift_management_tab(self):
        """Setup shift management tab with shift list and controls."""
        if not self.shift_management_tab:
            return
        
        button_frame = ttk.Frame(self.shift_management_tab)
        button_frame.pack(fill=tk.X, pady=5)
        
        add_button = ttk.Button(button_frame, text="Add Shift", command=self.add_shift)
        add_button.pack(side=tk.LEFT, padx=5)
        
        # --- ADD THESE TWO LINES ---
        ttk.Button(button_frame, text="Edit Shift", command=self.edit_shift).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Delete Shift", command=self.delete_shift).pack(side=tk.LEFT, padx=5)
        # --- END ADD ---
        refresh_button = ttk.Button(button_frame, text="Refresh", command=self.refresh_shift_data)
        refresh_button.pack(side=tk.LEFT, padx=5)
        
        
        self.shift_tree = ttk.Treeview(self.shift_management_tab, columns=('ID', 'Name', 'Start Time', 'End Time'), show='headings')
        
        
        self.shift_tree.heading('ID', text='ID')
        self.shift_tree.heading('Name', text='Name')
        self.shift_tree.heading('Start Time', text='Start Time')
        self.shift_tree.heading('End Time', text='End Time')
        
        
        self.shift_tree.column('ID', width=40)
        self.shift_tree.column('Name', width=150)
        self.shift_tree.column('Start Time', width=100)
        self.shift_tree.column('End Time', width=100)
        
        
        shift_scrollbar = ttk.Scrollbar(self.shift_management_tab, orient=tk.VERTICAL, command=self.shift_tree.yview)
        self.shift_tree.configure(yscroll=shift_scrollbar.set)
        
        
        self.shift_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        shift_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    def setup_holiday_management_tab(self):
        """Setup holiday management tab with holiday list and controls."""
        if not self.holiday_management_tab:
            return
        
        button_frame = ttk.Frame(self.holiday_management_tab)
        button_frame.pack(fill=tk.X, pady=5)
        
        add_button = ttk.Button(button_frame, text="Add Holiday", command=self.add_holiday)
        add_button.pack(side=tk.LEFT, padx=5)
        
        # --- ADD THESE TWO LINES ---
        ttk.Button(button_frame, text="Edit Holiday", command=self.edit_holiday).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Delete Holiday", command=self.delete_holiday).pack(side=tk.LEFT, padx=5)
        # --- END ADD ---
        refresh_button = ttk.Button(button_frame, text="Refresh", command=self.refresh_holiday_data)
        refresh_button.pack(side=tk.LEFT, padx=5)
        
        
        self.holiday_tree = ttk.Treeview(self.holiday_management_tab, columns=('ID', 'Date', 'Name', 'Paid'), show='headings')
        
        
        self.holiday_tree.heading('ID', text='ID')
        self.holiday_tree.heading('Date', text='Date')
        self.holiday_tree.heading('Name', text='Name')
        self.holiday_tree.heading('Paid', text='Paid')
        
        
        self.holiday_tree.column('ID', width=40)
        self.holiday_tree.column('Date', width=100)
        self.holiday_tree.column('Name', width=200)
        self.holiday_tree.column('Paid', width=60)
        
        
        holiday_scrollbar = ttk.Scrollbar(self.holiday_management_tab, orient=tk.VERTICAL, command=self.holiday_tree.yview)
        self.holiday_tree.configure(yscroll=holiday_scrollbar.set)
        
        
        self.holiday_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        holiday_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    def setup_leave_management_tab(self):
        """Setup leave management tab with leave requests and approvals."""
        if not self.leave_management_tab:
            return
        
        button_frame = ttk.Frame(self.leave_management_tab)
        button_frame.pack(fill=tk.X, pady=5)
        
        approve_button = ttk.Button(button_frame, text="Approve", command=self.approve_leave_request)
        approve_button.pack(side=tk.LEFT, padx=5)
        
        reject_button = ttk.Button(button_frame, text="Reject", command=self.reject_leave_request)
        reject_button.pack(side=tk.LEFT, padx=5)
        
        refresh_button = ttk.Button(button_frame, text="Refresh", command=self.refresh_leave_data)
        refresh_button.pack(side=tk.LEFT, padx=5)
        
        
        self.leave_tree = ttk.Treeview(self.leave_management_tab, columns=('ID', 'Staff Code', 'Name', 'Start Date', 'End Date', 'Reason', 'Status'), show='headings')
        
        
        self.leave_tree.heading('ID', text='ID')
        self.leave_tree.heading('Staff Code', text='Staff Code')
        self.leave_tree.heading('Name', text='Name')
        self.leave_tree.heading('Start Date', text='Start Date')
        self.leave_tree.heading('End Date', text='End Date')
        self.leave_tree.heading('Reason', text='Reason')
        self.leave_tree.heading('Status', text='Status')
        
        
        self.leave_tree.column('ID', width=40)
        self.leave_tree.column('Staff Code', width=100)
        self.leave_tree.column('Name', width=150)
        self.leave_tree.column('Start Date', width=100)
        self.leave_tree.column('End Date', width=100)
        self.leave_tree.column('Reason', width=200)
        self.leave_tree.column('Status', width=80)
        
        
        leave_scrollbar = ttk.Scrollbar(self.leave_management_tab, orient=tk.VERTICAL, command=self.leave_tree.yview)
        self.leave_tree.configure(yscroll=leave_scrollbar.set)
        
        
        self.leave_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        leave_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    def setup_dashboard_tab(self):
        """Setup dashboard tab with analytics and statistics."""
        if not self.dashboard_tab:
            return
        
        controls_frame = ttk.Frame(self.dashboard_tab)
        controls_frame.pack(fill=tk.X, pady=5, padx=10)
        
        ttk.Label(controls_frame, text="Date Range:").pack(side=tk.LEFT, padx=5)
        self.dashboard_start_date_var = tk.StringVar()
        self.dashboard_start_date_entry = ttk.Entry(controls_frame, textvariable=self.dashboard_start_date_var, width=12)
        self.dashboard_start_date_entry.pack(side=tk.LEFT, padx=2)
        
        ttk.Button(controls_frame, text="📅", command=self.pick_dashboard_start_date).pack(side=tk.LEFT)
        
        ttk.Label(controls_frame, text="to").pack(side=tk.LEFT, padx=5)
        
        self.dashboard_end_date_var = tk.StringVar()
        self.dashboard_end_date_entry = ttk.Entry(controls_frame, textvariable=self.dashboard_end_date_var, width=12)
        self.dashboard_end_date_entry.pack(side=tk.LEFT, padx=2)
        
        ttk.Button(controls_frame, text="📅", command=self.pick_dashboard_end_date).pack(side=tk.LEFT)
        
        ttk.Button(controls_frame, text="Generate Dashboard", command=self.generate_dashboard).pack(side=tk.LEFT, padx=10)
        
        
        today = datetime.now().strftime('%Y-%m-%d')
        thirty_days_ago = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
        self.dashboard_start_date_var.set(thirty_days_ago)
        self.dashboard_end_date_var.set(today)
        
        
        self.dashboard_frame = ttk.Frame(self.dashboard_tab)
        self.dashboard_frame.pack(fill=tk.BOTH, expand=True, pady=5, padx=10)
        
        
        self.dashboard_status_label = ttk.Label(self.dashboard_frame, text="")
        self.dashboard_status_label.pack(pady=10)
    
    def setup_settings_tab(self):
        """Setup settings tab with system configuration."""
        if not self.settings_tab:
            return
        
        # Create main container with scrollbar
        main_container = ttk.Frame(self.settings_tab)
        main_container.pack(fill=tk.BOTH, expand=True)
        
        # Create canvas and scrollbar
        canvas = tk.Canvas(main_container)
        scrollbar = ttk.Scrollbar(main_container, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)
        
        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        # Mouse wheel scrolling
        def on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        
        canvas.bind("<MouseWheel>", on_mousewheel)
        
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # === PASSWORD SECTION ===
        password_frame = ttk.LabelFrame(scrollable_frame, text="Change Admin Password", padding="10")
        password_frame.pack(fill=tk.X, pady=10, padx=10)
        
        current_password_frame = ttk.Frame(password_frame)
        current_password_frame.pack(fill=tk.X, pady=5)
        ttk.Label(current_password_frame, text="Current Password:").pack(side=tk.LEFT, padx=5)
        self.current_password_entry = ttk.Entry(current_password_frame, width=20, show="*")
        self.current_password_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        
        new_password_frame = ttk.Frame(password_frame)
        new_password_frame.pack(fill=tk.X, pady=5)
        ttk.Label(new_password_frame, text="New Password:").pack(side=tk.LEFT, padx=5)
        self.new_password_entry = ttk.Entry(new_password_frame, width=20, show="*")
        self.new_password_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        
        change_password_button = ttk.Button(password_frame, text="Change Password", command=self.change_admin_password)
        change_password_button.pack(pady=5)
        
        # === BACKUP SECTION ===
        backup_frame = ttk.LabelFrame(scrollable_frame, text="Database Backup", padding="10")
        backup_frame.pack(fill=tk.X, pady=10, padx=10)
        
        ttk.Button(backup_frame, text="Create Backup", command=self.create_backup).pack(pady=5)
        self.backup_status = ttk.Label(backup_frame, text="")
        self.backup_status.pack()
        
        # === WHATSAPP SETTINGS SECTION (ADD THIS) ===
        wa_frame = ttk.LabelFrame(scrollable_frame, text="WhatsApp Automation", padding="10")
        wa_frame.pack(fill=tk.X, pady=10, padx=10)
        
        ttk.Label(wa_frame, text="Group Name (Exact Spelling):").pack(side=tk.LEFT, padx=5)
        self.wa_group_var = tk.StringVar()
        self.wa_group_entry = ttk.Entry(wa_frame, textvariable=self.wa_group_var, width=30)
        self.wa_group_entry.pack(side=tk.LEFT, padx=5)
        
        ttk.Button(wa_frame, text="Save Group Name", command=self.save_whatsapp_setting).pack(side=tk.LEFT, padx=5)

        # === QUESTIONS SECTION ===
        questions_frame = ttk.LabelFrame(scrollable_frame, text="Clock-Out Questions", padding="10")
        questions_frame.pack(fill=tk.X, pady=10, padx=10)
        
        ttk.Button(questions_frame, text="Manage Question Tree", command=self.open_question_editor).pack(pady=5)
        self.questions_status = ttk.Label(questions_frame, text="")
        self.questions_status.pack()
        
        # === ARCHIVE FOLDER SECTION (NEW) ===
        archive_frame = ttk.LabelFrame(scrollable_frame, text="Clock-Out Archives", padding="10")
        archive_frame.pack(fill=tk.X, pady=10, padx=10)
        
        ttk.Label(archive_frame, text="Auto-saved clock-out images and metadata").pack(pady=5)
        ttk.Button(archive_frame, text="Open Archive Folder", command=self.open_archive_folder).pack(pady=5)
        self.archive_status = ttk.Label(archive_frame, text="")
        self.archive_status.pack()

    def setup_audit_log_tab(self):
        """Setup audit log tab with system activity logs."""
        if not self.audit_log_tab:
            return
        
        refresh_button = ttk.Button(self.audit_log_tab, text="Refresh Log", command=self.refresh_audit_log)
        refresh_button.pack(pady=5)

        self.audit_tree = ttk.Treeview(self.audit_log_tab, columns=('Timestamp', 'Details'), show='headings')
        self.audit_tree.heading('Timestamp', text='Timestamp')
        self.audit_tree.heading('Details', text='Action Details')
        self.audit_tree.column('Timestamp', width=180)
        self.audit_tree.column('Details', width=400)

        audit_scrollbar = ttk.Scrollbar(self.audit_log_tab, orient=tk.VERTICAL, command=self.audit_tree.yview)
        self.audit_tree.configure(yscroll=audit_scrollbar.set)

        self.audit_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        audit_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def setup_detailed_report_tab(self):
        """Setup payroll and detailed report tab."""
        if not self.detailed_report_tab:
            return
        
        container = ttk.Frame(self.detailed_report_tab, padding=10)
        container.pack(fill=tk.BOTH, expand=True)
        
        # Toolbar
        toolbar = ttk.Frame(container)
        toolbar.pack(fill=tk.X, pady=4)
        
        # Staff selection
        ttk.Label(toolbar, text="Staff:").pack(side=tk.LEFT, padx=2)
        self.payroll_staff_var = tk.StringVar()
        self.payroll_staff_dropdown = ttk.Combobox(toolbar, textvariable=self.payroll_staff_var, 
                                            width=15, state="readonly")
        self.payroll_staff_dropdown.pack(side=tk.LEFT, padx=2)
        self.payroll_staff_dropdown.set("All Staff")
        ttk.Button(toolbar, text="Refresh Staff", command=self.load_staff_list).pack(side=tk.LEFT, padx=2)
        
        # Date range selection
        ttk.Label(toolbar, text="From:").pack(side=tk.LEFT, padx=2)
        self.payroll_start_date_var = tk.StringVar()
        self.payroll_start_date_entry = ttk.Entry(toolbar, textvariable=self.payroll_start_date_var, width=12)
        self.payroll_start_date_entry.pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="📅", command=self.pick_payroll_start_date).pack(side=tk.LEFT, padx=2)
        
        ttk.Label(toolbar, text="To:").pack(side=tk.LEFT, padx=2)
        self.payroll_end_date_var = tk.StringVar()
        self.payroll_end_date_entry = ttk.Entry(toolbar, textvariable=self.payroll_end_date_var, width=12)
        self.payroll_end_date_entry.pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="📅", command=self.pick_payroll_end_date).pack(side=tk.LEFT, padx=2)
        
        # Buttons
        ttk.Button(toolbar, text="Generate Report", command=self.generate_detailed_report).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Export All", command=self.export_all_staff_report).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Export Selected", command=self.export_selected_staff_report).pack(side=tk.LEFT, padx=2)
        
        # TreeView for report data
        tree_frame = ttk.Frame(container)
        tree_frame.pack(fill=tk.BOTH, expand=True, pady=4)
        
        cols = ('ID', 'Staff Code', 'Staff Name', 'Date', 'Clock In', 'Clock Out', 'Hours', 'Break Hours', 'Net Hours')
        self.payroll_tree = ttk.Treeview(tree_frame, columns=cols, show='headings')
        
        # CRITICAL: Configure column widths and headings
        widths = (50, 100, 150, 100, 100, 100, 80, 80, 80)
        for c, w in zip(cols, widths):
            self.payroll_tree.heading(c, text=c)
            self.payroll_tree.column(c, width=w, minwidth=w, anchor='center' if c in ('ID', 'Hours', 'Break Hours', 'Net Hours') else 'w')
        
        vbar = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.payroll_tree.yview)
        hbar = ttk.Scrollbar(tree_frame, orient=tk.HORIZONTAL, command=self.payroll_tree.xview)
        self.payroll_tree.configure(yscrollcommand=vbar.set, xscrollcommand=hbar.set)
        
        self.payroll_tree.pack(side="left", fill="both", expand=True)
        vbar.pack(side="right", fill="y")
        hbar.pack(side="bottom", fill="x")
        
        # Summary label
        self.payroll_summary_label = ttk.Label(container, text="", font=("Arial", 10, "bold"))
        self.payroll_summary_label.pack(pady=5)
        
        # Status label
        self.payroll_status = ttk.Label(container, text="Click Generate Report to load data", foreground="blue")
        self.payroll_status.pack(pady=2)
        
        # Initialize date variables with current month
        today = datetime.now()
        first_day = today.replace(day=1)
        self.payroll_start_date_var.set(first_day.strftime('%Y-%m-%d'))
        self.payroll_end_date_var.set(today.strftime('%Y-%m-%d'))


    def generate_detailed_report(self):
        """Generate detailed payroll and attendance report"""
        try:
            # Get selected staff
            staff_selection = self.payroll_staff_var.get()
            staff_code = None
            if staff_selection and staff_selection != "All Staff":
                try:
                    staff_code = staff_selection.split(' - ')[0]
                except (IndexError, AttributeError):
                    staff_code = staff_selection

            start_date = self.payroll_start_date_var.get()
            end_date = self.payroll_end_date_var.get()
            
            # Validate dates
            try:
                start_date_obj = datetime.strptime(start_date, '%Y-%m-%d')
                end_date_obj = datetime.strptime(end_date, '%Y-%m-%d')
                if start_date_obj > end_date_obj:
                    self.payroll_status.config(text="Start date cannot be after end date", foreground="red")
                    return
            except ValueError:
                self.payroll_status.config(text="Invalid date format. Use YYYY-MM-DD", foreground="red")
                return
            
            # Get admin password
            password = self.password_entry.get().strip()
            if not password:
                self.payroll_status.config(text="Admin password required", foreground="red")
                return
            
            # Show loading status
            self.payroll_status.config(text="Loading data...", foreground="blue")
            self.root.update_idletasks()
            
            # Request data from server
            payload = {
                "password": password,
                "start_date": start_date,
                "end_date": end_date
            }
            
            # Only include staff_code if a specific staff is selected
            if staff_code:
                payload["staff_code"] = staff_code
            
            # Make API request
            response = requests.post(
                f"{self.server_url}/api/generate_detailed_report", 
                json=payload, 
                timeout=15
            )
            
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    # Clear existing data
                    for item in self.payroll_tree.get_children():
                        self.payroll_tree.delete(item)
                    
                    records = data.get('data', [])
                    
                    if not records:
                        self.payroll_status.config(text="No records found for selected criteria", foreground="orange")
                        return
                    
                    # Insert new data with proper error handling
                    inserted_count = 0
                    total_net_hours = 0
                    
                    for record in records:
                        try:
                            # Extract values with defaults
                            rec_id = str(record.get('id', ''))
                            rec_staff_code = str(record.get('staff_code', ''))
                            rec_staff_name = str(record.get('staff_name', ''))
                            rec_date = str(record.get('date', ''))
                            rec_clock_in = str(record.get('clock_in', ''))
                            rec_clock_out = str(record.get('clock_out', ''))
                            rec_hours = float(record.get('hours_worked', 0))
                            rec_break = float(record.get('break_hours', 0))
                            rec_net = float(record.get('net_hours', 0))
                            
                            # Format hours for display
                            hours_display = f"{rec_hours:.2f}"
                            break_display = f"{rec_break:.2f}"
                            net_display = f"{rec_net:.2f}"
                            
                            # Insert into tree
                            self.payroll_tree.insert('', 'end', values=(
                                rec_id,
                                rec_staff_code,
                                rec_staff_name,
                                rec_date,
                                rec_clock_in,
                                rec_clock_out,
                                hours_display,
                                break_display,
                                net_display
                            ))
                            
                            inserted_count += 1
                            total_net_hours += rec_net
                            
                        except Exception as e:
                            print(f"ERROR inserting record {record.get('id')}: {e}")
                            continue
                    
                    # Force UI refresh
                    self.payroll_tree.update_idletasks()
                    
                    # Update summary
                    summary_text = f"Total Records: {inserted_count} | Total Net Hours: {total_net_hours:.2f}"
                    self.payroll_summary_label.config(text=summary_text)
                    
                    # Update status
                    staff_text = f" for {staff_selection}" if staff_selection != "All Staff" else ""
                    self.payroll_status.config(
                        text=f"Loaded {inserted_count} records{staff_text}", 
                        foreground="green"
                    )
                else:
                    error_msg = data.get('message', 'Unknown error')
                    self.payroll_status.config(text=f"Error: {error_msg}", foreground="red")
            else:
                self.payroll_status.config(text=f"Server error: {response.status_code}", foreground="red")
                
        except requests.exceptions.RequestException as e:
            self.payroll_status.config(text=f"Connection error: {str(e)}", foreground="red")
        except Exception as e:
            self.payroll_status.config(text=f"Error: {str(e)}", foreground="red")
            print(f"DEBUG: Full error: {e}")
            import traceback
            traceback.print_exc()

    def export_all_staff_report(self):
        """Export ALL staff – ultra-detailed Excel with proper shift-based overtime calculation"""
        try:
            password = self.password_entry.get().strip()
            if not password:
                self.payroll_status.config(text="Admin password required", foreground="red")
                return

            start_date = self.payroll_start_date_var.get()
            end_date = self.payroll_end_date_var.get()

            # --- Fetch Data ---
            att_resp = requests.post(
                f"{self.server_url}/api/generate_detailed_report",
                json={"password": password, "start_date": start_date, "end_date": end_date},
                timeout=15
            )
            if not (att_resp.status_code == 200 and att_resp.json().get("success")):
                self.payroll_status.config(text="Failed to fetch data", foreground="red")
                return
            attendance = att_resp.json().get("data", [])

            if not attendance:
                self.payroll_status.config(text="No data to export", foreground="orange")
                return

            # --- Supporting Data ---
            staff_resp = requests.post(f"{self.server_url}/api/get_staff", json={"password": password}, timeout=5)
            staff_list = staff_resp.json().get("data", []) if staff_resp.ok else []
            staff_dict = {s["staff_code"]: s for s in staff_list}

            shift_resp = requests.post(f"{self.server_url}/api/get_shifts", json={"password": password}, timeout=5)
            shifts_list = shift_resp.json().get("data", []) if shift_resp.ok else []
            shifts_dict = {s["id"]: s for s in shifts_list}

            hol_resp = requests.post(f"{self.server_url}/api/get_holidays", json={"password": password}, timeout=5)
            holidays = {h["date"]: h for h in hol_resp.json().get("data", [])} if hol_resp.ok else {}

            leave_resp = requests.post(f"{self.server_url}/api/get_leave_requests", json={"password": password}, timeout=5)
            leaves = leave_resp.json().get("data", []) if leave_resp.ok else []

            # --- Calculate Expected Hours Per Staff ---
            def get_expected_hours(staff_code):
                """Get expected shift hours for a staff member"""
                staff = staff_dict.get(staff_code)
                if not staff:
                    return 8.0  # Default fallback
                
                shift_id = staff.get("shift_id")
                if not shift_id or shift_id not in shifts_dict:
                    return 8.0  # Default if no shift assigned
                
                shift = shifts_dict[shift_id]
                start_time = shift.get("start_time", "09:00")
                end_time = shift.get("end_time", "17:00")
                
                try:
                    start_h = int(start_time.split(":")[0])
                    start_m = int(start_time.split(":")[1])
                    end_h = int(end_time.split(":")[0])
                    end_m = int(end_time.split(":")[1])
                    
                    expected_hours = (end_h + end_m/60.0) - (start_h + start_m/60.0)
                    return max(expected_hours, 0)
                except:
                    return 8.0

            def get_overtime(staff_code, net_hours):
                """Calculate overtime based on staff's assigned shift"""
                expected = get_expected_hours(staff_code)
                return max(net_hours - expected, 0)

            # --- Enrich Data ---
            enriched = []
            for rec in attendance:
                code = rec.get("staff_code")
                date = rec.get("date")
                net_h = float(rec.get("net_hours", 0))
                
                staff = staff_dict.get(code, {})
                rate = float(staff.get("hourly_rate", 0))
                expected_h = get_expected_hours(code)
                overtime = get_overtime(code, net_h)
                
                regular_hours = min(net_h, expected_h)
                regular_pay = regular_hours * rate
                overtime_multiplier = float(staff.get("overtime_multiplier", 1.0))
                overtime_pay = overtime * rate * overtime_multiplier  # 1.5x for overtime
                total_earnings = regular_pay + overtime_pay

                is_hol = date in holidays
                on_leave = any(l["start_date"] <= date <= l["end_date"] and l["staff_code"] == code for l in leaves)
                
                shift_name = "No Shift"
                if staff.get("shift_id") and staff["shift_id"] in shifts_dict:
                    shift_name = shifts_dict[staff["shift_id"]].get("name", "Unknown")

                enriched.append({
                    "ID": rec.get("id",""),
                    "Staff Code": code,
                    "Staff Name": rec.get("staff_name",""),
                    "Shift": shift_name,
                    "Expected Hours": expected_h,
                    "Date": date,
                    "Clock In": rec.get("clock_in",""),
                    "Clock Out": rec.get("clock_out",""),
                    "Hours Worked": float(rec.get("hours_worked", 0)),
                    "Break Hours": float(rec.get("break_hours", 0)),
                    "Net Hours": net_h,
                    "Regular Hours": regular_hours,
                    "Overtime Hours": overtime,
                    "Hourly Rate": rate,
                    "Regular Pay": regular_pay,
                    "Overtime Pay": overtime_pay,
                    "OT Multiplier": overtime_multiplier,
                    "Total Earnings": total_earnings,
                    "Is Holiday": "Yes" if is_hol else "No",
                    "Holiday Name": holidays.get(date, {}).get("name", "") if is_hol else "",
                    "On Leave": "Yes" if on_leave else "No",
                    "Leave Reason": next((l["reason"] for l in leaves if l["start_date"] <= date <= l["end_date"] and l["staff_code"] == code), "") if on_leave else "",
                    "Notes": rec.get("notes",""),
                    "Session Type": rec.get("session_type","")
                })

            df_details = pd.DataFrame(enriched)

            # --- Summary by Staff ---
            df_summary = df_details.groupby(["Staff Code","Staff Name", "Shift", "Expected Hours"]).agg(
                Total_Days=("Date","count"),
                Total_Net_Hours=("Net Hours","sum"),
                Total_Regular_Hours=("Regular Hours","sum"),
                Total_Overtime=("Overtime Hours","sum"),
                Regular_Pay=("Regular Pay","sum"),
                Overtime_Pay=("Overtime Pay","sum"),
                Total_Earnings=("Total Earnings","sum")
            ).reset_index()
            df_summary["Avg Hours/Day"] = df_summary["Total_Net_Hours"] / df_summary["Total_Days"]

            # --- Save to Excel ---
            filename = filedialog.asksaveasfilename(
                defaultextension=".xlsx",
                filetypes=[("Excel files","*.xlsx")],
                initialfile=f"Payroll_Detailed_{start_date}_to_{end_date}.xlsx"
            )
            if not filename:
                return

            with pd.ExcelWriter(filename, engine="xlsxwriter") as writer:
                workbook = writer.book
                
                # Formats
                header_fmt = workbook.add_format({"bold":True, "fg_color":"#D7E4BC", "border":1})
                info_fmt = workbook.add_format({"bold":True, "bg_color":"#E8F4F8", "border":1})
                val_fmt = workbook.add_format({"border":1})
                money_fmt = workbook.add_format({"border":1, "num_format":"#,##0.00"})
                total_fmt = workbook.add_format({"bold":True, "fg_color":"#4472C4", "font_color":"white", "border":1})
                
                # Details Sheet
                df_details.to_excel(writer, sheet_name="Details", index=False)
                ws_det = writer.sheets["Details"]
                for c, col in enumerate(df_details.columns):
                    ws_det.write(0, c, col, header_fmt)
                ws_det.autofilter(f"A1:{chr(65+len(df_details.columns)-1)}{len(df_details)+1}")
                ws_det.freeze_panes(1, 0)
                
                # Format money columns
                money_cols = ["Regular Pay", "Overtime Pay", "Total Earnings"]
                for col_name in money_cols:
                    if col_name in df_details.columns:
                        col_idx = df_details.columns.get_loc(col_name)
                        ws_det.set_column(col_idx, col_idx, 12, money_fmt)

                # Summary Sheet
                df_summary.to_excel(writer, sheet_name="Summary", index=False)
                ws_sum = writer.sheets["Summary"]
                for c, col in enumerate(df_summary.columns):
                    ws_sum.write(0, c, col, header_fmt)

                # Totals Row
                data_rows = len(df_summary)
                if data_rows > 0:
                    tot_row = data_rows + 1
                    ws_sum.write(tot_row, 0, "TOTALS", total_fmt)
                    ws_sum.write(tot_row, 1, "", total_fmt)
                    ws_sum.write(tot_row, 2, "", total_fmt)
                    ws_sum.write(tot_row, 3, "", total_fmt)
                    for c in range(4, len(df_summary.columns)):
                        ws_sum.write_formula(tot_row, c, f"=SUM({chr(65+c)}2:{chr(65+c)}{tot_row})", total_fmt)

                    # Chart
                    chart = workbook.add_chart({"type": "column"})
                    chart.add_series({
                        "name": "Total Earnings",
                        "categories": ["Summary", 1, 1, data_rows, 1],
                        "values": ["Summary", 1, 10, data_rows, 10],
                    })
                    chart.set_title({"name": "Earnings by Staff"})
                    ws_sum.insert_chart("M2", chart)

                # Info Sheet
                ws_info = workbook.add_worksheet("Info")
                ws_info.set_column(0, 1, 30)
                
                ws_info.write("A1", "PAYROLL REPORT", info_fmt)
                ws_info.write("A2", "Date Range:", info_fmt)
                ws_info.write("B2", f"{start_date} to {end_date}", val_fmt)
                ws_info.write("A3", "Generated:", info_fmt)
                ws_info.write("B3", datetime.now().strftime("%Y-%m-%d %H:%M:%S"), val_fmt)
                ws_info.write("A4", "Total Staff:", info_fmt)
                ws_info.write("B4", len(df_summary), val_fmt)
                ws_info.write("A5", "Total Records:", info_fmt)
                ws_info.write("B5", len(df_details), val_fmt)
                ws_info.write("A6", "Total Net Hours:", info_fmt)
                ws_info.write("B6", f"{df_details['Net Hours'].sum():.2f}", val_fmt)
                ws_info.write("A7", "Total Regular Pay:", info_fmt)
                ws_info.write("B7", f"{df_details['Regular Pay'].sum():.2f} EGP", money_fmt)
                ws_info.write("A8", "Total Overtime Pay:", info_fmt)
                ws_info.write("B8", f"{df_details['Overtime Pay'].sum():.2f} EGP", money_fmt)
                ws_info.write("A9", "Grand Total:", info_fmt)
                ws_info.write("B9", f"{df_details['Total Earnings'].sum():.2f} EGP", money_fmt)

                # Raw Data
                pd.DataFrame(attendance).to_excel(writer, sheet_name="Raw", index=False)

            self.payroll_status.config(text=f"Exported: {filename}", foreground="green")
            messagebox.showinfo("Success", f"Detailed payroll report exported!\n\n{filename}")

        except Exception as e:
            self.payroll_status.config(text=f"Error: {e}", foreground="red")
            print(f"Export error: {e}")
            import traceback
            traceback.print_exc()

    def export_selected_staff_report(self):
        """Export single staff report with accurate shift-based calculations"""
        try:
            password = self.password_entry.get().strip()
            if not password:
                self.payroll_status.config(text="Admin password required", foreground="red")
                return

            staff_selection = self.payroll_staff_var.get()
            if staff_selection == "All Staff":
                messagebox.showinfo("Info", "Use 'Export All Staff' instead")
                return

            staff_code = staff_selection.split(' - ')[0]
            staff_name = staff_selection.split(' - ', 1)[1]
            start_date = self.payroll_start_date_var.get()
            end_date = self.payroll_end_date_var.get()

            # Fetch attendance
            att_resp = requests.post(
                f"{self.server_url}/api/generate_detailed_report",
                json={"password": password, "start_date": start_date, "end_date": end_date, "staff_code": staff_code},
                timeout=15
            )
            if not (att_resp.status_code == 200 and att_resp.json().get("success")):
                self.payroll_status.config(text="No data for this staff", foreground="orange")
                return
            attendance = att_resp.json().get("data", [])

            if not attendance:
                self.payroll_status.config(text="No records found", foreground="orange")
                return

            # Fetch staff details
            staff_resp = requests.post(f"{self.server_url}/api/get_staff", json={"password": password}, timeout=5)
            staff = next((s for s in staff_resp.json().get("data",[]) if s["staff_code"] == staff_code), {})
            rate = float(staff.get("hourly_rate", 0))
            overtime_multiplier = float(staff.get("overtime_multiplier", 1.0))

            # Get shift info
            shift_resp = requests.post(f"{self.server_url}/api/get_shifts", json={"password": password}, timeout=5)
            shifts_list = shift_resp.json().get("data", []) if shift_resp.ok else []
            shifts_dict = {s["id"]: s for s in shifts_list}
            
            shift_id = staff.get("shift_id")
            shift_name = "No Shift"
            expected_hours = 8.0
            
            if shift_id and shift_id in shifts_dict:
                shift = shifts_dict[shift_id]
                shift_name = shift.get("name", "Unknown")
                try:
                    start_time = shift.get("start_time", "09:00")
                    end_time = shift.get("end_time", "17:00")
                    start_h = int(start_time.split(":")[0])
                    start_m = int(start_time.split(":")[1])
                    end_h = int(end_time.split(":")[0])
                    end_m = int(end_time.split(":")[1])
                    expected_hours = (end_h + end_m/60.0) - (start_h + start_m/60.0)
                except:
                    expected_hours = 8.0

            # Get holidays/leaves
            hol_resp = requests.post(f"{self.server_url}/api/get_holidays", json={"password": password}, timeout=5)
            holidays = {h["date"]: h for h in hol_resp.json().get("data",[])}

            leave_resp = requests.post(f"{self.server_url}/api/get_leave_requests", json={"password": password}, timeout=5)
            leaves = [l for l in leave_resp.json().get("data",[]) if l["staff_code"] == staff_code]

            # Process records
            enriched = []
            for rec in attendance:
                date = rec.get("date")
                net_h = float(rec.get("net_hours", 0))
                
                regular_hours = min(net_h, expected_hours)
                overtime = max(net_h - expected_hours, 0)
                regular_pay = regular_hours * rate
                overtime_pay = overtime * rate * overtime_multiplier
                total_earnings = regular_pay + overtime_pay
                
                is_hol = date in holidays
                on_leave = any(l["start_date"] <= date <= l["end_date"] for l in leaves)

                enriched.append({
                    "ID": rec.get("id",""),
                    "Staff Code": staff_code,
                    "Staff Name": staff_name,
                    "Shift": shift_name,
                    "Expected Hours": expected_hours,
                    "Date": date,
                    "Clock In": rec.get("clock_in",""),
                    "Clock Out": rec.get("clock_out",""),
                    "Hours Worked": float(rec.get("hours_worked", 0)),
                    "Break Hours": float(rec.get("break_hours", 0)),
                    "Net Hours": net_h,
                    "Regular Hours": regular_hours,
                    "Overtime": overtime,
                    "Hourly Rate": rate,
                    "Regular Pay": regular_pay,
                    "Overtime Pay": overtime_pay,
                    "OT Multiplier": overtime_multiplier,
                    "Total Earnings": total_earnings,
                    "Is Holiday": "Yes" if is_hol else "No",
                    "Holiday Name": holidays.get(date, {}).get("name", "") if is_hol else "",
                    "On Leave": "Yes" if on_leave else "No",
                    "Leave Reason": next((l["reason"] for l in leaves if l["start_date"] <= date <= l["end_date"]), "") if on_leave else "",
                    "Notes": rec.get("notes",""),
                    "Session Type": rec.get("session_type","")
                })

            df_details = pd.DataFrame(enriched)
            
            # Summary
            total_days = len(df_details)
            total_net = df_details["Net Hours"].sum()
            total_reg = df_details["Regular Hours"].sum()
            total_ot = df_details["Overtime"].sum()
            total_reg_pay = df_details["Regular Pay"].sum()
            total_ot_pay = df_details["Overtime Pay"].sum()
            total_earn = df_details["Total Earnings"].sum()

            summary_data = [{
                "Staff Code": staff_code, 
                "Staff Name": staff_name,
                "Shift": shift_name,
                "Expected Hours/Day": expected_hours,
                "Total Days": total_days, 
                "Total Net Hours": round(total_net,2),
                "Total Regular Hours": round(total_reg,2),
                "Total Overtime": round(total_ot,2), 
                "Regular Pay": round(total_reg_pay,2),
                "Overtime Pay": round(total_ot_pay,2),
                "Total Earnings": round(total_earn,2),
                "Avg Hours/Day": round(total_net/total_days, 2) if total_days else 0
            }]
            df_summary = pd.DataFrame(summary_data)

            # Save
            filename = filedialog.asksaveasfilename(
                defaultextension=".xlsx",
                initialfile=f"Payroll_{staff_code}_{staff_name}_{start_date}_to_{end_date}.xlsx"
            )
            if not filename:
                return

            with pd.ExcelWriter(filename, engine="xlsxwriter") as writer:
                workbook = writer.book
                
                header_fmt = workbook.add_format({"bold":True, "fg_color":"#D7E4BC", "border":1})
                info_fmt = workbook.add_format({"bold":True, "bg_color":"#E8F4F8", "border":1})
                val_fmt = workbook.add_format({"border":1})
                money_fmt = workbook.add_format({"border":1, "num_format":"#,##0.00"})
                
                # Details
                df_details.to_excel(writer, sheet_name="Details", index=False)
                ws_det = writer.sheets["Details"]
                for c, col in enumerate(df_details.columns):
                    ws_det.write(0, c, col, header_fmt)

                # Summary
                df_summary.to_excel(writer, sheet_name="Summary", index=False)
                ws_sum = writer.sheets["Summary"]
                for c, col in enumerate(df_summary.columns):
                    ws_sum.write(0, c, col, header_fmt)

                # Info
                ws_info = workbook.add_worksheet("Info")
                ws_info.set_column(0, 1, 30)
                
                ws_info.write("A1", "STAFF PAYROLL REPORT", info_fmt)
                ws_info.write("A2", "Staff:", info_fmt)
                ws_info.write("B2", f"{staff_code} - {staff_name}", val_fmt)
                ws_info.write("A3", "Shift:", info_fmt)
                ws_info.write("B3", f"{shift_name} ({expected_hours}h)", val_fmt)
                ws_info.write("A4", "Date Range:", info_fmt)
                ws_info.write("B4", f"{start_date} to {end_date}", val_fmt)
                ws_info.write("A5", "Total Days:", info_fmt)
                ws_info.write("B5", total_days, val_fmt)
                ws_info.write("A6", "Regular Pay:", info_fmt)
                ws_info.write("B6", f"{total_reg_pay:.2f} EGP", money_fmt)
                ws_info.write("A7", "Overtime Pay:", info_fmt)
                ws_info.write("B7", f"{total_ot_pay:.2f} EGP", money_fmt)
                ws_info.write("A8", "Total Earnings:", info_fmt)
                ws_info.write("B8", f"{total_earn:.2f} EGP", money_fmt)

                pd.DataFrame(attendance).to_excel(writer, sheet_name="Raw", index=False)

            self.payroll_status.config(text=f"Exported: {staff_name}", foreground="green")
            messagebox.showinfo("Success", f"Report exported successfully!")

        except Exception as e:
            self.payroll_status.config(text=f"Error: {e}", foreground="red")
            import traceback
            traceback.print_exc()

    

    


    # Add these helper methods for date selection

    def pick_payroll_start_date(self):
        top = tk.Toplevel(self.root)
        top.title("Select Start Date")
        top.geometry("300x250")
        
        cal = DateEntry(top, width=12, background='darkblue', foreground='darkgreen', borderwidth=2)
        cal.pack(padx=20, pady=20)
        
        def set_date():
            selected_date = cal.get_date().strftime('%Y-%m-%d')
            self.payroll_start_date_var.set(selected_date)
            top.destroy()
        
        button_frame = ttk.Frame(top)
        button_frame.pack(pady=10)
        ttk.Button(button_frame, text="OK", command=set_date).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Cancel", command=top.destroy).pack(side=tk.LEFT, padx=5)

    def pick_payroll_end_date(self):
        top = tk.Toplevel(self.root)
        top.title("Select End Date")
        top.geometry("300x250")
        
        cal = DateEntry(top, width=12, background='darkblue', foreground='darkgreen', borderwidth=2)
        cal.pack(padx=20, pady=20)
        
        def set_date():
            selected_date = cal.get_date().strftime('%Y-%m-%d')
            self.payroll_end_date_var.set(selected_date)
            top.destroy()
        
        button_frame = ttk.Frame(top)
        button_frame.pack(pady=10)
        ttk.Button(button_frame, text="OK", command=set_date).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Cancel", command=top.destroy).pack(side=tk.LEFT, padx=5)

    # Add the method to load payroll data

    def load_payroll_data(self):
        pw = getattr(self, 'password_entry', None)
        if not pw or not pw.get():
            self.payroll_status.config(text="Admin login required", foreground="red")
            return
        
        try:
            # Get parameters
            start_date = self.payroll_start_date_var.get()
            end_date = self.payroll_end_date_var.get()
            staff_filter = self.payroll_staff_var.get()
            
            # Prepare request payload
            payload = {
                "password": pw.get().strip(),
                "start_date": start_date,
                "end_date": end_date
            }
            
            # Make API request
            response = requests.post(f"{self.server_url}/api/get_attendance", json=payload, timeout=10)
            response.raise_for_status()
            data = response.json()
            
            if not data.get('success'):
                raise ValueError(data.get('message', 'Failed to load attendance data'))
            
            # Clear existing data
            for item in self.payroll_tree.get_children():
                self.payroll_tree.delete(item)
            
            for item in self.summary_tree.get_children():
                self.summary_tree.delete(item)
            
            # Load attendance data
            attendance_data = data.get('data', [])
            summary_data = data.get('summary', {})
            
            # Filter by staff if needed
            if staff_filter != "All Staff":
                try:
                    selected_staff_code = staff_filter.split(' - ')[0]
                    attendance_data = [record for record in attendance_data if record.get('staff_code') == selected_staff_code]
                except (IndexError, AttributeError):
                    pass
            
            # Populate attendance tree
            for record in attendance_data:
                self.payroll_tree.insert('', 'end', values=(
                    record.get('id', ''),
                    record.get('staff_code', ''),
                    record.get('name', ''),
                    record.get('clock_in', ''),
                    record.get('clock_out', ''),
                    record.get('hours', 0),
                    record.get('hourly_rate', 0),
                    record.get('earnings', 0),
                    record.get('session_type', '')
                ))
            
            # Populate summary tree
            for staff_code, staff_data in summary_data.items():
                # Filter by staff if needed
                if staff_filter != "All Staff" and staff_filter != f"{staff_code} - {staff_data.get('name', '')}":
                    continue
                    
                self.summary_tree.insert('', 'end', values=(
                    staff_code,
                    staff_data.get('name', ''),
                    round(staff_data.get('total_hours', 0), 2),
                    round(staff_data.get('total_earnings', 0), 2)
                ))
            
            self.payroll_status.config(text=f"Loaded {len(attendance_data)} attendance records", foreground="green")
            
        except requests.exceptions.RequestException as e:
            self.payroll_status.config(text=f"Connection error: {str(e)}", foreground="red")
            messagebox.showerror("Connection Error", f"Failed to connect to server: {e}")
        except Exception as e:
            self.payroll_status.config(text=f"Error: {str(e)}", foreground="red")
            messagebox.showerror("Error", f"Failed to load payroll data: {e}")

    # Add the method to export payroll data to Excel

    def export_payroll_excel(self):
        pw = getattr(self, 'password_entry', None)
        if not pw or not pw.get():
            self.payroll_status.config(text="Admin login required", foreground="red")
            return
        
        try:
            # Get parameters
            start_date = self.payroll_start_date_var.get()
            end_date = self.payroll_end_date_var.get()
            
            # Prepare request payload
            payload = {
                "password": pw.get().strip(),
                "start_date": start_date,
                "end_date": end_date
            }
            
            # Make API request to generate Excel
            response = requests.post(f"{self.server_url}/api/generate_excel", json=payload, timeout=30)
            response.raise_for_status()
            data = response.json()
            
            if not data.get('success'):
                raise ValueError(data.get('message', 'Failed to generate Excel'))
            
            # Get the Excel data
            excel_data = data.get('excel_data')
            filename = data.get('filename', f"payroll_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx")
            
            # Ask user where to save the file
            save_path = filedialog.asksaveasfilename(
                defaultextension=".xlsx",
                filetypes=[("Excel files", "*.xlsx"), ("All files", "*.*")],
                initialfile=filename
            )
            
            if not save_path:
                return  # User cancelled
            
            # Decode and save the Excel file
            excel_bytes = base64.b64decode(excel_data)
            with open(save_path, 'wb') as f:
                f.write(excel_bytes)
            
            self.payroll_status.config(text=f"Excel report saved to {save_path}", foreground="green")
            messagebox.showinfo("Export Complete", f"Payroll report exported to {save_path}")
            
        except requests.exceptions.RequestException as e:
            self.payroll_status.config(text=f"Connection error: {str(e)}", foreground="red")
            messagebox.showerror("Connection Error", f"Failed to connect to server: {e}")
        except Exception as e:
            self.payroll_status.config(text=f"Error: {str(e)}", foreground="red")
            messagebox.showerror("Error", f"Failed to export payroll data: {e}")


    def load_payroll_data(self):
        pw = getattr(self, 'password_entry', None)
        if not pw or not pw.get():
            self.payroll_status.config(text="Admin login required", foreground="red")
            return
        
        try:
            response = requests.post(f"{self.server_url}/api/get_attendance",
                                    json={"password": pw.get().strip()}, timeout=10)
            response.raise_for_status()
            resp_data = response.json()
            
            if not resp_data.get('success'):
                raise ValueError(resp_data.get('message', 'Server returned success=False'))
            
            records = resp_data.get('data', [])
            
            # Clear existing items
            for i in self.payroll_tree.get_children():
                self.payroll_tree.delete(i)
            
            # Get filter values
            staff_filter = self.payroll_staff_var.get() or "All Staff"
            start_date = (self.payroll_start_date_var.get() or "").strip()
            end_date = (self.payroll_end_date_var.get() or "").strip()
            
            # Extract staff code if specific staff selected
            selected_staff_code = None
            if staff_filter != "All Staff":
                try:
                    selected_staff_code = staff_filter.split(' - ')[0]
                except (IndexError, AttributeError):
                    selected_staff_code = staff_filter
            
            # Filter and display records
            count = 0
            
            for rec in records:
                # Apply staff filter
                if selected_staff_code and rec.get('staff_code', '') != selected_staff_code:
                    continue
                
                clock_in_str = rec.get('clock_in', '')
                clock_out_str = rec.get('clock_out', '')
                
                # Skip records without proper clock in
                if not clock_in_str or clock_in_str.lower() in ['active', 'on_break']:
                    continue
                    
                try:
                    clock_in_dt = datetime.fromisoformat(clock_in_str)
                    record_date = clock_in_dt.strftime('%Y-%m-%d')
                    clock_in_time = clock_in_dt.strftime('%H:%M:%S')
                    
                    # Apply date filters
                    if start_date and record_date < start_date:
                        continue
                    if end_date and record_date > end_date:
                        continue
                    
                    # Process clock out
                    clock_out_time = ''
                    hours = 0.0
                    
                    if clock_out_str and clock_out_str.lower() not in ['active', 'on_break']:
                        try:
                            clock_out_dt = datetime.fromisoformat(clock_out_str)
                            clock_out_time = clock_out_dt.strftime('%H:%M:%S')
                            hours = round((clock_out_dt - clock_in_dt).total_seconds() / 3600, 2)
                        except (ValueError, TypeError):
                            pass 
                    
                    # Get notes
                    notes_value = rec.get('notes', '')
                    notes_display = notes_value[:50] + ('...' if len(notes_value) > 50 else '')
                    
                    # Add to tree
                    self.payroll_tree.insert('', 'end', values=(
                        rec.get('id'),
                        rec.get('staff_code'),
                        rec.get('name'),
                        record_date,
                        clock_in_time,
                        clock_out_time,
                        f"{hours:.2f}",
                        notes_display
                    ))
                    count += 1
                except (ValueError, TypeError):
                    continue
            
            self.payroll_status.config(text=f"Loaded {count} records", foreground="green")
        
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Connection Error", f"Failed to connect to server: {e}")
            self.payroll_status.config(text="Connection failed", foreground="red")
        except Exception as e:
            messagebox.showerror("Error", f"An unexpected error occurred: {e}")
            self.payroll_status.config(text="Load failed", foreground="red")

    def export_payroll(self):
        if not hasattr(self, 'payroll_tree'):
            return
            
        items = self.payroll_tree.get_children()
        if not items:
            messagebox.showwarning("No Data", "No data to export.")
            return
        
        # Get filter values for filename
        staff_filter = self.payroll_staff_var.get() or "All Staff"
        start_date = (self.payroll_start_date_var.get() or "").strip() or "all"
        end_date = (self.payroll_end_date_var.get() or "").strip() or "all"
        
        # Generate filename with filters
        staff_name = "all_staff"
        if staff_filter != "All Staff":
            try:
                staff_name = staff_filter.split(' - ')[0]
            except (IndexError, AttributeError):
                staff_name = staff_filter.replace(" ", "_")
        
        filename = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel files", "*.xlsx"), ("All files", "*.*")],
            initialfile=f"payroll_{staff_name}_{start_date}_to_{end_date}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        )
        
        if not filename:
            return
        
        # Prepare data
        data = []
        for item in items:
            values = self.payroll_tree.item(item, 'values')
            if len(values) >= 8:  # Make sure we have all expected values
                data.append({
                    'ID': values[0] or '',
                    'Staff Code': values[1] or '',
                    'Name': values[2] or '',
                    'Date': values[3] or '',
                    'Clock In': values[4] or '',
                    'Clock Out': values[5] or '',
                    'Hours': values[6] or '',
                    'Notes': values[7] or ''
                })
        
        # Create DataFrame and save
        df = pd.DataFrame(data)
        try:
            df.to_excel(filename, index=False)
            self.payroll_status.config(text=f"Exported to {filename}", foreground="green")
            messagebox.showinfo("Export Complete", f"Data exported to {filename}")
        except Exception as e:
            messagebox.showerror("Export Failed", f"Failed to export data: {str(e)}")
        
    def pick_payroll_start_date(self):
        top = tk.Toplevel(self.root)
        top.title("Select Start Date")
        top.geometry("300x250")
        
        cal = DateEntry(top, width=12, background='darkblue', foreground='darkgreen', borderwidth=2)
        cal.pack(padx=20, pady=20)
        
        def set_date():
            selected_date = cal.get_date().strftime('%Y-%m-%d')
            self.payroll_start_date_var.set(selected_date)
            top.destroy()
        
        button_frame = ttk.Frame(top)
        button_frame.pack(pady=10)
        ttk.Button(button_frame, text="OK", command=set_date).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Cancel", command=top.destroy).pack(side=tk.LEFT, padx=5)

    def pick_payroll_end_date(self):
        top = tk.Toplevel(self.root)
        top.title("Select End Date")
        top.geometry("300x250")
        
        cal = DateEntry(top, width=12, background='darkblue', foreground='darkgreen', borderwidth=2)
        cal.pack(padx=20, pady=20)
        
        def set_date():
            selected_date = cal.get_date().strftime('%Y-%m-%d')
            self.payroll_end_date_var.set(selected_date)
            top.destroy()
        
        button_frame = ttk.Frame(top)
        button_frame.pack(pady=10)
        ttk.Button(button_frame, text="OK", command=set_date).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Cancel", command=top.destroy).pack(side=tk.LEFT, padx=5)
    
    
    def pick_start_date(self):
        top = tk.Toplevel(self.root)
        top.title("Select Start Date")
        cal = DateEntry(top, width=12, background='darkblue',
                        foreground='white', borderwidth=2)
        cal.pack(padx=10, pady=10)
        
        def set_date():
            self.date_filter_var.get().set(cal.get_date().strftime('%Y-%m-%d'))
            top.destroy()
        
        ttk.Button(top, text="OK", command=set_date).pack(pady=5)
    
    def pick_end_date(self):
        top = tk.Toplevel(self.root)
        top.title("Select End Date")
        cal = DateEntry(top, width=12, background='darkblue',
                        foreground='white', borderwidth=2)
        cal.pack(padx=10, pady=10)
        
        def set_date():
            self.end_date_var.set(cal.get_date().strftime('%Y-%m-%d'))
            top.destroy()
        
        ttk.Button(top, text="OK", command=set_date).pack(pady=5)
    
    def pick_dashboard_start_date(self):
        top = tk.Toplevel(self.root)
        top.title("Select Start Date")
        cal = DateEntry(top, width=12, background='darkblue',
                        foreground='white', borderwidth=2)
        cal.pack(padx=10, pady=10)
        
        def set_date():
            self.dashboard_start_date_var.set(cal.get_date().strftime('%Y-%m-%d'))
            top.destroy()
        
        ttk.Button(top, text="OK", command=set_date).pack(pady=5)
    
    def pick_dashboard_end_date(self):
        top = tk.Toplevel(self.root)
        top.title("Select End Date")
        cal = DateEntry(top, width=12, background='darkblue',
                        foreground='white', borderwidth=2)
        cal.pack(padx=10, pady=10)
        
        def set_date():
            self.dashboard_end_date_var.set(cal.get_date().strftime('%Y-%m-%d'))
            top.destroy()
        
        ttk.Button(top, text="OK", command=set_date).pack(pady=5)
    
    def pick_report_start_date(self):
        top = tk.Toplevel(self.root)
        top.title("Select Start Date")
        cal = DateEntry(top, width=12, background='darkblue',
                        foreground='white', borderwidth=2)
        cal.pack(padx=10, pady=10)
        
        def set_date():
            self.payroll_start_date_var.set(cal.get_date().strftime('%Y-%m-%d'))
            top.destroy()
        
        ttk.Button(top, text="OK", command=set_date).pack(pady=5)
    
    def pick_report_end_date(self):
        top = tk.Toplevel(self.root)
        top.title("Select End Date")
        cal = DateEntry(top, width=12, background='darkblue',
                        foreground='white', borderwidth=2)
        cal.pack(padx=10, pady=10)
        
        def set_date():
            self.payroll_end_date_var.set(cal.get_date().strftime('%Y-%m-%d'))
            top.destroy()
        
        ttk.Button(top, text="OK", command=set_date).pack(pady=5)
    
    def pick_notes_start_date(self):
        top = tk.Toplevel(self.root)
        top.title("Select Start Date")
        cal = DateEntry(top, width=12, background='darkblue',
                        foreground='white', borderwidth=2)
        cal.pack(padx=10, pady=10)
        
        def set_date():
            self.notes_start_date_var.set(cal.get_date().strftime('%Y-%m-%d'))
            top.destroy()
        
        ttk.Button(top, text="OK", command=set_date).pack(pady=5)
    
    def pick_notes_end_date(self):
        top = tk.Toplevel(self.root)
        top.title("Select End Date")
        cal = DateEntry(top, width=12, background='darkblue',
                        foreground='white', borderwidth=2)
        cal.pack(padx=10, pady=10)
        
        def set_date():
            self.notes_end_date_var.set(cal.get_date().strftime('%Y-%m-%d'))
            top.destroy()
        
        ttk.Button(top, text="OK", command=set_date).pack(pady=5)

    def check_staff_status(self, event=None):
        """Check staff status with proper validation"""
        staff_code = self.current_staff_code
        
        if not staff_code:
            self.status_display.config(text="رجاء اكتب كود الموظف", foreground="blue")
            self.main_action_button.config(state="disabled")
            self.break_button.config(state="disabled")
            self.return_button.config(state="disabled")
            self.leave_button.config(state="disabled")
            return
        
        # If in offline mode, show warning but allow basic functionality
        if self.offline_mode:
            self.status_display.config(
                text=f"وضع عدم الاتصال: {staff_code} (قد لا يكون صالحاً)", 
                foreground="orange"
            )
            self.main_action_button.config(state="normal")
            self.break_button.config(state="disabled")
            self.return_button.config(state="disabled")
            self.leave_button.config(state="disabled")
            return
        
        try:
            # Validate staff code against database
            response = requests.post(
                f"{self.server_url}/api/validate_staff",
                json={"staff_code": staff_code},
                timeout=5
            )
            
            if response.status_code == 200:
                data = response.json()
                if data.get('success') and data.get('valid'):
                    staff_name = data.get('name', staff_code)
                    self.status_display.config(
                        text=f"موظف صالح: {staff_name} ({staff_code})", 
                        foreground="green"
                    )
                    self.main_action_button.config(state="normal")
                    self.break_button.config(state="normal")
                    self.leave_button.config(state="normal")
                    
                    # Check current status
                    self.check_current_status()
                else:
                    self.status_display.config(
                        text=f"كود موظف غير صالح: {staff_code}", 
                        foreground="red"
                    )
                    self.disable_all_buttons()
            else:
                # Server responded but with error
                self.status_display.config(
                    text=f"خطأ في التحقق: {staff_code}", 
                    foreground="orange"
                )
                self.main_action_button.config(state="normal")
                self.break_button.config(state="disabled")
                self.return_button.config(state="disabled")
                self.leave_button.config(state="disabled")
                
        except requests.exceptions.RequestException:
            # Network error - might be offline
            self.status_display.config(
                text=f"خطأ في الشبكة: {staff_code}", 
                foreground="orange"
            )
            self.main_action_button.config(state="normal")
            self.break_button.config(state="disabled")
            self.return_button.config(state="disabled")
            self.leave_button.config(state="disabled")
        except Exception as e:
            # Unexpected error
            self.status_display.config(
                text=f"خطأ غير متوقع: {str(e)}", 
                foreground="red"
            )
            self.disable_all_buttons()

    def disable_all_buttons(self):
        """Disable all action buttons"""
        self.main_action_button.config(state="disabled")
        self.break_button.config(state="disabled")
        self.return_button.config(state="disabled")
        self.leave_button.config(state="disabled")

    def check_current_status(self):
        """Check the current attendance status of the staff member"""
        try:
            response = requests.post(
                f"{self.server_url}/api/get_current_status",
                json={"staff_code": self.current_staff_code},
                timeout=5
            )
            
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    status = data.get('status', 'unknown')
                    
                    if status == 'clocked_in':
                        self.main_action_button.config(text="Clock Out")
                        self.break_button.config(state="normal")
                        self.return_button.config(state="disabled")
                    elif status == 'on_break':
                        self.main_action_button.config(text="Clock Out")
                        self.break_button.config(state="disabled")
                        self.return_button.config(state="normal")
                    elif status == 'clocked_out':
                        self.main_action_button.config(text="Clock In")
                        self.break_button.config(state="disabled")
                        self.return_button.config(state="disabled")
                    else:
                        self.main_action_button.config(text="Clock In")
                        self.break_button.config(state="disabled")
                        self.return_button.config(state="disabled")
                        
        except:
            # If we can't check status, assume clocked out
            self.main_action_button.config(text="Clock In")
            self.break_button.config(state="disabled")
            self.return_button.config(state="disabled")

    def reset_attendance_ui(self):
        self.status_display.config(text="رجاء اكتب كود الموظف", foreground="blue")
        self.main_action_button.config(text="Clock In", state="disabled")
        self.break_button.config(state="disabled")
        self.return_button.config(state="disabled")
        self.leave_button.config(state="disabled")

    def main_action(self):
        staff_code = self.current_staff_code
        
        if not staff_code:
            return
        
        # CHECK IF OFFLINE
        if self.offline_mode or not self.server_url:
            self._handle_offline_action(staff_code)
            return
        
        # ONLINE - Try server
        try:
            response = requests.post(f"{self.server_url}/api/get_active_session", 
                                json={"staff_code": staff_code}, timeout=5)
            
            if response.status_code == 200:
                data = response.json()
                if data.get('is_active'):
                    # CLOCK OUT - Cache questions first
                    self._cache_questions_if_needed()
                    self._show_questions_dialog(staff_code)
                else:
                    # CLOCK IN
                    self._do_clock_in(staff_code)
            else:
                self._handle_offline_action(staff_code)
                
        except requests.exceptions.RequestException:
            self._handle_offline_action(staff_code)

    def _cache_questions_if_needed(self):
        """Cache questions for offline use"""
        if not self.offline_manager:
            return
        
        try:
            q_response = requests.get(f"{self.server_url}/api/questions_get_tree", timeout=2)
            if q_response.status_code == 200:
                q_data = q_response.json()
                if q_data.get('success'):
                    questions_tree = q_data.get('tree', [])
                    self.offline_manager.cache_questions_tree(questions_tree)
        except:
            pass  # Already have cache or will get default questions

    def _handle_offline_action(self, staff_code):
        """Handle clock in/out in offline mode"""
        if not self.offline_manager:
            messagebox.showerror("Error", "Offline mode unavailable")
            return
        
        # Check local state
        unsynced = self.offline_manager.get_unsynced_attendance()
        last_action = None
        for rec in unsynced:
            if rec.get('staff_code') == staff_code:
                last_action = rec
        
        if last_action and not last_action.get('clock_out'):
            # CLOCK OUT OFFLINE - Use cached questions
            questions_tree = self.offline_manager.get_cached_questions() if self.offline_manager else []
            
            if questions_tree:
                dlg = QuestionsDialog(self, questions_tree, staff_code)
                self.root.wait_window(dlg)
                notes = dlg.result if dlg.result else "{}"
            else:
                # Fallback to simple notes
                notes = simpledialog.askstring("Clock Out Notes", 
                                            "Enter notes (offline mode):", 
                                            parent=self.root) or "{}"
            
            self.offline_manager.record_attendance(staff_code, "", datetime.now().isoformat(), 
                                                datetime.now().isoformat(), notes)
            self.status_display.config(text=f"✓ Clocked out (OFFLINE): {staff_code}", foreground="orange")
            self.main_action_button.config(text="Clock In")
        else:
            # CLOCK IN OFFLINE
            self.offline_manager.record_attendance(staff_code, "", datetime.now().isoformat(), None, "")
            self.status_display.config(text=f"✓ Clocked in (OFFLINE): {staff_code}", foreground="orange")
            self.main_action_button.config(text="Clock Out")

    def _do_clock_in(self, staff_code):
        """Online clock in"""
        try:
            response = requests.post(f"{self.server_url}/api/clock_in", 
                                json={"staff_code": staff_code}, timeout=5)
            if response.json().get('success'):
                self.status_display.config(text="Clocked in successfully")
                self.main_action_button.config(text="Clock Out")
        except:
            self._handle_offline_action(staff_code)

    def _show_questions_dialog(self, staff_code):
        """Online clock out with questions"""
        try:
            q_response = requests.get(f"{self.server_url}/api/questions_get_tree", timeout=5)
            q_data = q_response.json()
            questions_tree = q_data.get('tree', []) if q_data.get('success') else []
        except:
            questions_tree = []
        
        if questions_tree:
            dlg = QuestionsDialog(self, questions_tree, staff_code)
            self.root.wait_window(dlg)
            if dlg.result:
                try:
                    response = requests.post(f"{self.server_url}/api/clock_out", 
                                        json={"staff_code": staff_code, "notes": dlg.result}, timeout=5)
                    if response.json().get('success'):
                        self.status_display.config(text="Clocked out successfully")
                        self.main_action_button.config(text="Clock In")
                except:
                    self._handle_offline_action(staff_code)
        else:
            # No questions - direct clock out
            try:
                response = requests.post(f"{self.server_url}/api/clock_out", 
                                    json={"staff_code": staff_code, "notes": "{}"}, timeout=5)
                if response.json().get('success'):
                    self.status_display.config(text="Clocked out successfully")
                    self.main_action_button.config(text="Clock In")
            except:
                self._handle_offline_action(staff_code)

    def clock_in(self, staff_code):
        try:
            response = requests.post(
                f"{self.server_url}/api/clock_in",
                json={"staff_code": staff_code},
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    self.attendance_status.config(text=data.get('message', "Clocked in successfully"), foreground="green")
                    self.check_staff_status()
                else:
                    messagebox.showerror("Error", data.get('message', "Clock in failed"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def clock_out(self, staff_code):
        
        questions = [
            "ملاحظات/فواتير",
            "فواتير الشراء:",
            "حسابات التعاقدات (Pending):",
            "طلبات العملاء الخاصة:",
            "رسائل WhatsApp",
            "المصاريف والدرج:",
            "ملاحظات عامة"
        ]
        
        dialog = QuestionsDialog(self.root, questions, staff_code)
        self.root.wait_window(dialog)

        if dialog.result is None:
            return  

        notes = json.dumps(dialog.result)

        try:
            response = requests.post(
                f"{self.server_url}/api/clock_out",
                json={"staff_code": staff_code, "notes": notes},
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    self.attendance_status.config(text=data.get('message', "Clocked out successfully"), foreground="green")
                    self.check_staff_status()
                else:
                    messagebox.showerror("Error", data.get('message', "Clock out failed"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def start_break(self, staff_code):
        try:
            response = requests.post(
                f"{self.server_url}/api/clock_break",
                json={"staff_code": staff_code},
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    self.attendance_status.config(text=data.get('message', "Break started successfully"), foreground="green")
                    self.check_staff_status()
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to start break"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def end_break(self, staff_code):
        try:
            response = requests.post(
                f"{self.server_url}/api/clock_return_from_break",
                json={"staff_code": staff_code},
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    self.attendance_status.config(text=data.get('message', "Returned from break successfully"), foreground="green")
                    self.check_staff_status()
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to return from break"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def request_leave(self):
        staff_code = self.current_staff_code
        if not staff_code:
            messagebox.showerror("Error", "Please enter a staff code")
            return
        
        dialog = LeaveRequestDialog(self.root, staff_code)
        self.root.wait_window(dialog)
        
        if dialog.result is None:
            return  
        
        try:
            response = requests.post(
                f"{self.server_url}/api/submit_leave_request",
                json=dialog.result,
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    messagebox.showinfo("Success", data.get('message', "Leave request submitted successfully"))
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to submit leave request"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")


    def admin_login(self):
        """Authenticate admin and enable admin tabs."""
        password = self.password_entry.get().strip()
        if not password:
            self.admin_status.config(text="Please enter password", foreground="red")
            return
            
        try:
            response = requests.post(f"{self.server_url}/api/admin_login", 
                                    json={"password": password}, timeout=5)
            data = response.json()
            
            if data.get('success'):
                self.admin_status.config(text="✓ Logged in", foreground="green")
                self.admin_last_activity = time.time()
                
                # Enable all admin tabs dynamically
                tab_count = len(self.admin_notebook.tabs())
                for i in range(tab_count):
                    try:
                        self.admin_notebook.tab(i, state="normal")
                    except:
                        pass
                
                # Load staff list for tabs that need it (in background)
                threading.Thread(target=self.load_staff_list, daemon=True).start()
                
                # Start admin session timeout timer
                self.start_admin_timer()
            else:
                self.admin_status.config(text="✗ Login failed - wrong password", foreground="red")
                self.password_entry.delete(0, tk.END)
        except requests.exceptions.Timeout:
            self.admin_status.config(text="✗ Server timeout", foreground="red")
        except Exception as e:
            print(f"[ERROR] Admin login error: {e}")
            self.admin_status.config(text=f"✗ Error: {str(e)[:40]}", foreground="red")


    def start_admin_timer(self):
        """Start the admin session timeout timer"""
        self.admin_last_activity = time.time()
        
        # Cancel any existing timer
        if self.admin_timer:
            self.root.after_cancel(self.admin_timer)
        
        # Set new timer for admin timeout (15 minutes = 900000 ms)
        self.admin_timer = self.root.after(self.admin_timeout * 1000, self.admin_timeout_handler)

    def admin_timeout_handler(self):
        """Handle admin session timeout after inactivity."""
        # Disable all admin tabs
        try:
            tab_count = len(self.admin_notebook.tabs())
            for i in range(tab_count):
                try:
                    self.admin_notebook.tab(i, state="disabled")
                except:
                    pass
        except:
            pass
                        
        # Clear admin status
        self.admin_status.config(text="Session timed out", foreground="red")
                        
        # Clear password field
        if hasattr(self, 'password_entry'):
            self.password_entry.delete(0, tk.END)
                        
        # Show message
        messagebox.showwarning("Session Timeout", "Admin session has timed out due to inactivity. Please log in again.")

    def reset_admin_timer(self):
        """Reset the admin session timer on activity"""
        if hasattr(self, 'admin_timer') and self.admin_timer:
            self.admin_last_activity = time.time()
            # Cancel existing timer and start a new one
            self.root.after_cancel(self.admin_timer)
            self.admin_timer = self.root.after(self.admin_timeout * 1000, self.admin_timeout_handler)

    def admin_timeout_logout(self):
        
        if hasattr(self, 'password_entry'):
            self.password_entry.delete(0, tk.END)
            self.admin_status.config(text="Logged out due to inactivity", foreground="orange")
            
            for i in range(10):
                self.admin_notebook.tab(i, state="disabled")

    def _admin_pw(self):
        pw = self.password_entry.get().strip()
        if not pw:
            messagebox.showerror("Error", "Admin password required")
            return None
        return pw

    def crm_refresh_leads(self):
        
        pw = self.password_entry.get().strip()
        if not pw:
            messagebox.showerror("Error", "Admin password required")
            return

        try:
            r = requests.post(f"{self.server_url}/api/crm_get_leads",
                            json={"password": pw}, timeout=8)
            r.raise_for_status()
            data = r.json()
            if not data.get('success'):
                raise ValueError(data.get('message', 'Unknown error'))

            
            for i in self.crm_tree.get_children():
                self.crm_tree.delete(i)

            
            for lead in data.get('leads', []):
                self.crm_tree.insert('', 'end', values=(
                    lead.get('id'),
                    lead.get('name'),
                    lead.get('phone'),
                    lead.get('status'),
                    lead.get('target'),
                    lead.get('assigned_to'),
                    (lead.get('notes') or '')[:50] + ('...' if len(lead.get('notes',''))>50 else ''),
                    lead.get('created_at','')[:19].replace('T',' ')
                ))

            self.crm_status.config(text=f"{len(data.get('leads',[]))} leads – up to date")
        except Exception as e:
            messagebox.showerror("CRM Error", f"Refresh failed: {e}")
            self.crm_status.config(text="Refresh failed", foreground="red")

    def crm_add_lead(self):
        dlg = CrmLeadDialog(self.root, title="Add Lead", server_url=self.server_url,
                            admin_pw=self._admin_pw())
        self.root.wait_window(dlg)
        if dlg.result:
            self.crm_refresh_leads()

    def crm_edit_lead(self):
        sel = self.crm_tree.selection()
        if not sel:
            messagebox.showwarning("Select", "Please select a lead")
            return
        item = self.crm_tree.item(sel[0])['values']
        lead_id = item[0]

        
        pw = self._admin_pw()
        if not pw: return
        try:
            r = requests.post(f"{self.server_url}/api/crm_get_lead",
                            json={"password": pw, "lead_id": lead_id}, timeout=5)
            lead = r.json().get('lead')
        except:
            messagebox.showerror("Error", "Could not fetch lead data")
            return

        dlg = CrmLeadDialog(self.root, title="Edit Lead", server_url=self.server_url,
                            admin_pw=pw, lead_data=lead)
        self.root.wait_window(dlg)
        if dlg.result:
            self.crm_refresh_leads()

    def crm_delete_lead(self):
        sel = self.crm_tree.selection()
        if not sel:
            messagebox.showwarning("Select", "Please select a lead")
            return
        lead_id = self.crm_tree.item(sel[0])['values'][0]

        if not messagebox.askyesno("Delete", "Delete this lead permanently?"):
            return

        pw = self._admin_pw()
        if not pw: return
        try:
            r = requests.post(f"{self.server_url}/api/crm_delete_lead",
                            json={"password": pw, "lead_id": lead_id}, timeout=5)
            resp = r.json()
            if resp.get('success'):
                self.crm_status.config(text="Lead deleted")
                self.crm_refresh_leads()
            else:
                raise ValueError(resp.get('message'))
        except Exception as e:
            messagebox.showerror("Error", f"Delete failed: {e}")

    def crm_change_target(self):
        sel = self.crm_tree.selection()
        if not sel:
            messagebox.showwarning("Select", "Please select a lead")
            return
        lead_id = self.crm_tree.item(sel[0])['values'][0]

        
        pw = self._admin_pw()
        if not pw: return
        try:
            r = requests.post(f"{self.server_url}/api/crm_get_targets",
                            json={"password": pw}, timeout=5)
            targets = r.json().get('targets', [])
        except:
            targets = []

        target = simpledialog.askstring(
            "Change Target",
            "New target (choose from list or type):",
            initialvalue=self.crm_tree.item(sel[0])['values'][4])
        if target is None: return
        if target not in targets:
            if not messagebox.askyesno("New Target", f"'{target}' is not in the master list. Add it?"):
                return

        try:
            r = requests.post(f"{self.server_url}/api/crm_update_target",
                            json={"password": pw, "lead_id": lead_id, "target": target}, timeout=5)
            if r.json().get('success'):
                self.crm_status.config(text=f"Target → {target}")
                self.crm_refresh_leads()
        except Exception as e:
            messagebox.showerror("Error", f"Target update failed: {e}")
    
    

    def refresh_attendance_data(self):
        
        pw = self.password_entry.get().strip()
        if not pw:
            messagebox.showerror("Error", "Admin password required")
            return

        start = self.att_start_date.get_date().strftime('%Y-%m-%d')
        end = self.att_end_date.get_date().strftime('%Y-%m-%d')

        try:
            r = requests.post(f"{self.server_url}/api/get_attendance",
                            json={"password": pw, "start_date": start, "end_date": end}, timeout=10)
            r.raise_for_status()
            data = r.json()
            if not data.get('success'):
                raise ValueError(data.get('message', 'Unknown error'))

            
            for i in self.attendance_tree.get_children():
                self.attendance_tree.delete(i)

            
            for rec in data.get('data', []):
                clock_out = rec['clock_out'] if rec['clock_out'] != 'Active' else 'Active'
                
                
                if rec['clock_out'] != 'Active':
                    hours = rec['hours']
                    earnings = rec['earnings']
                else:
                    hours = 0.0
                    earnings = 0.0
                    
                self.attendance_tree.insert('', 'end', values=(
                    rec['id'],
                    rec['staff_code'],
                    rec['name'],
                    rec['clock_in'],
                    clock_out,
                    f"{hours:.2f}",
                    f"{earnings:.2f}",
                    rec.get('notes') or '',
                    rec['session_type']
                ))

            self.attendance_status.config(text=f"{len(data.get('data',[]))} records – up to date", foreground="green")
        except Exception as e:
            messagebox.showerror("Refresh Error", f"Failed to load data:\n{e}")
            self.attendance_status.config(text="Refresh failed", foreground="red")

    def refresh_staff_data(self):
        """Refresh staff data for all dropdowns that need it"""
        try:
            pw = getattr(self, 'password_entry', None)
            if not pw or not pw.get():
                return
                
            response = requests.post(f"{self.server_url}/api/get_staff",
                                    json={"password": pw.get().strip()}, timeout=5)
            data = response.json()
            
            if data.get('success'):
                staff_list = [(s['staff_code'], s['name']) for s in data.get('data', [])]
                formatted_staff = [f"{code} - {name}" for code, name in staff_list]
                
                # Update Notes Export dropdown
                if hasattr(self, 'notes_staff_dropdown'):
                    self.notes_staff_dropdown['values'] = ["All Staff"] + formatted_staff
                
                # Update Payroll & Attendance dropdown if it exists
                if hasattr(self, 'payroll_staff_dropdown'):
                    self.payroll_staff_dropdown['values'] = ["All Staff"] + formatted_staff
                
                # Update any other staff dropdowns you might have
                # For example, if you have a general staff_dropdown:
                if hasattr(self, 'staff_dropdown'):
                    self.staff_dropdown['values'] = formatted_staff
                    
                # Update status if available
                if hasattr(self, 'notes_status'):
                    self.notes_status.config(text=f"Loaded {len(staff_list)} staff members", foreground="green")
                if hasattr(self, 'payroll_status'):
                    self.payroll_status.config(text=f"Loaded {len(staff_list)} staff members", foreground="green")
                    
            else:
                error_msg = data.get('message', 'Unknown error')
                if hasattr(self, 'notes_status'):
                    self.notes_status.config(text=f"Failed to load staff: {error_msg}", foreground="red")
                if hasattr(self, 'payroll_status'):
                    self.payroll_status.config(text=f"Failed to load staff: {error_msg}", foreground="red")
                    
        except Exception as e:
            error_msg = str(e)
            if hasattr(self, 'notes_status'):
                self.notes_status.config(text=f"Error loading staff: {error_msg}", foreground="red")
            if hasattr(self, 'payroll_status'):
                self.payroll_status.config(text=f"Error loading staff: {error_msg}", foreground="red")

    def refresh_shift_data(self):
        if not self.connected:
            messagebox.showerror("Error", "Not connected to server")
            return
        
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/get_shifts",
                json={"password": password},
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    
                    for item in self.shift_tree.get_children():
                        self.shift_tree.delete(item)
                    
                    
                    for record in data.get('data', []):
                        self.shift_tree.insert('', 'end', values=(
                            record.get('id'),
                            record.get('name'),
                            record.get('start_time'),
                            record.get('end_time')
                        ))
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to get shift data"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def refresh_holiday_data(self):
        if not self.connected:
            messagebox.showerror("Error", "Not connected to server")
            return
        
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/get_holidays",
                json={"password": password},
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    
                    for item in self.holiday_tree.get_children():
                        self.holiday_tree.delete(item)
                    
                    
                    for record in data.get('data', []):
                        self.holiday_tree.insert('', 'end', values=(
                            record.get('id'),
                            record.get('date'),
                            record.get('name'),
                            "Yes" if record.get('paid') else "No"
                        ))
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to get holiday data"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def refresh_leave_data(self):
        if not self.connected:
            messagebox.showerror("Error", "Not connected to server")
            return
        
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/get_leave_requests",
                json={"password": password},
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    
                    for item in self.leave_tree.get_children():
                        self.leave_tree.delete(item)
                    
                    
                    for record in data.get('data', []):
                        self.leave_tree.insert('', 'end', values=(
                            record.get('id'),
                            record.get('staff_code'),
                            record.get('name'),
                            record.get('start_date'),
                            record.get('end_date'),
                            record.get('reason'),
                            record.get('status')
                        ))
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to get leave data"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def approve_leave_request(self):
        selected_item = self.leave_tree.selection()
        if not selected_item:
            messagebox.showerror("Error", "Please select a leave request to approve")
            return
        
        item = self.leave_tree.item(selected_item[0])
        request_id = item['values'][0]
        
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/update_leave_request",
                json={
                    "password": password,
                    "request_id": request_id,
                    "status": "approved"
                },
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    messagebox.showinfo("Success", data.get('message', "Leave request approved"))
                    self.refresh_leave_data()
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to approve leave request"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def reject_leave_request(self):
        selected_item = self.leave_tree.selection()
        if not selected_item:
            messagebox.showerror("Error", "Please select a leave request to reject")
            return
        
        item = self.leave_tree.item(selected_item[0])
        request_id = item['values'][0]
        
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/update_leave_request",
                json={
                    "password": password,
                    "request_id": request_id,
                    "status": "rejected"
                },
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    messagebox.showinfo("Success", data.get('message', "Leave request rejected"))
                    self.refresh_leave_data()
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to reject leave request"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def add_staff(self):
        dialog = StaffDialog(self.root, self)
        self.root.wait_window(dialog)
        
        if dialog.result is None:
            return  
        
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/add_staff",
                json={
                    "password": password,
                    **dialog.result
                },
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    messagebox.showinfo("Success", data.get('message', "Staff added successfully"))
                    self.refresh_staff_data()
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to add staff"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def update_staff_management_display(self, staff_data):
        """Update the staff management tab with the provided staff data"""
        if not hasattr(self, 'staff_tree'):
            return
            
        # Clear existing data
        for item in self.staff_tree.get_children():
            self.staff_tree.delete(item)
        
        # Add new data
        for staff in staff_data:
            self.staff_tree.insert('', 'end', values=(
                staff.get('staff_code', ''),
                staff.get('name', ''),
                staff.get('position', ''),
                staff.get('department', ''),
                staff.get('email', ''),
                staff.get('phone', ''),
                staff.get('status', 'Active')
            ))

    def update_staff(self):
        selected_item = self.staff_tree.selection()
        if not selected_item:
            messagebox.showerror("Error", "Please select a staff member to update")
            return
        
        item = self.staff_tree.item(selected_item[0])
        staff_code = item['values'][0]
        
        dialog = StaffDialog(self.root, self, staff_code)
        self.root.wait_window(dialog)
        
        if dialog.result is None:
            return  
        
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/update_staff",
                json={
                    "password": password,
                    "staff_code": staff_code,
                    **dialog.result
                },
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    messagebox.showinfo("Success", data.get('message', "Staff updated successfully"))
                    self.refresh_staff_data()
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to update staff"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def delete_staff(self):
        selected_item = self.staff_tree.selection()
        if not selected_item:
            messagebox.showerror("Error", "Please select a staff member to delete")
            return
        
        item = self.staff_tree.item(selected_item[0])
        staff_code = item['values'][0]
        name = item['values'][1]
        
        # PREVENT SELF-DELETION
        if self.current_user and self.current_user.get('staff_code') == staff_code:
            messagebox.showerror("Error", "Cannot delete your own staff record")
            return
        
        if not messagebox.askyesno("Confirm Delete", f"Are you sure you want to delete {name} ({staff_code})?"):
            return
        
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/delete_staff",
                json={
                    "password": password,
                    "staff_code": staff_code
                },
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    messagebox.showinfo("Success", data.get('message', "Staff deleted successfully"))
                    self.refresh_staff_data()
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to delete staff"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def add_shift(self):
        dialog = ShiftDialog(self.root)
        self.root.wait_window(dialog)
        
        if dialog.result is None:
            return  
        
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/add_shift",
                json={
                    "password": password,
                    **dialog.result
                },
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    messagebox.showinfo("Success", data.get('message', "Shift added successfully"))
                    self.refresh_shift_data()
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to add shift"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def add_holiday(self):
        dialog = HolidayDialog(self.root)
        self.root.wait_window(dialog)
        
        if dialog.result is None:
            return  
        
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/add_holiday",
                json={
                    "password": password,
                    **dialog.result
                },
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    messagebox.showinfo("Success", data.get('message', "Holiday added successfully"))
                    self.refresh_holiday_data()
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to add holiday"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def edit_shift(self):
        selected_item = self.shift_tree.selection()
        if not selected_item:
            messagebox.showerror("Error", "Please select a shift to edit")
            return
        
        item = self.shift_tree.item(selected_item[0])
        values = item['values']
        
        # Prepare data for the dialog
        initial_data = {
            'id': values[0],
            'name': values[1],
            'start_time': values[2],
            'end_time': values[3]
        }
        
        dialog = ShiftDialog(self.root, initial_data=initial_data)
        self.root.wait_window(dialog)
        
        if dialog.result is None:
            return  
        
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/edit_shift",
                json={"password": password, **dialog.result},
                timeout=5
            )
            data = response.json()
            if data.get('success'):
                messagebox.showinfo("Success", "Shift updated successfully")
                self.refresh_shift_data()
            else:
                messagebox.showerror("Error", data.get('message', "Failed to update shift"))
        except Exception as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def delete_shift(self):
        selected_item = self.shift_tree.selection()
        if not selected_item:
            messagebox.showerror("Error", "Please select a shift to delete")
            return
        
        item = self.shift_tree.item(selected_item[0])
        shift_id = item['values'][0]
        shift_name = item['values'][1]

        if not messagebox.askyesno("Confirm Delete", f"Are you sure you want to delete shift: {shift_name}?"):
            return
        
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/delete_shift",
                json={"password": password, "id": shift_id},
                timeout=5
            )
            data = response.json()
            if data.get('success'):
                messagebox.showinfo("Success", "Shift deleted successfully")
                self.refresh_shift_data()
            else:
                messagebox.showerror("Error", data.get('message', "Failed to delete shift"))
        except Exception as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def edit_holiday(self):
        selected_item = self.holiday_tree.selection()
        if not selected_item:
            messagebox.showerror("Error", "Please select a holiday to edit")
            return
        
        item = self.holiday_tree.item(selected_item[0])
        values = item['values']
        
        # Prepare data for the dialog
        initial_data = {
            'id': values[0],
            'date': values[1],
            'name': values[2],
            'paid': True if values[3] == "Yes" else False
        }
        
        dialog = HolidayDialog(self.root, initial_data=initial_data)
        self.root.wait_window(dialog)
        
        if dialog.result is None:
            return  
        
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/edit_holiday",
                json={"password": password, **dialog.result},
                timeout=5
            )
            data = response.json()
            if data.get('success'):
                messagebox.showinfo("Success", "Holiday updated successfully")
                self.refresh_holiday_data()
            else:
                messagebox.showerror("Error", data.get('message', "Failed to update holiday"))
        except Exception as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def delete_holiday(self):
        selected_item = self.holiday_tree.selection()
        if not selected_item:
            messagebox.showerror("Error", "Please select a holiday to delete")
            return
        
        item = self.holiday_tree.item(selected_item[0])
        holiday_id = item['values'][0]
        holiday_name = item['values'][2]

        if not messagebox.askyesno("Confirm Delete", f"Are you sure you want to delete holiday: {holiday_name}?"):
            return
        
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/delete_holiday",
                json={"password": password, "id": holiday_id},
                timeout=5
            )
            data = response.json()
            if data.get('success'):
                messagebox.showinfo("Success", "Holiday deleted successfully")
                self.refresh_holiday_data()
            else:
                messagebox.showerror("Error", data.get('message', "Failed to delete holiday"))
        except Exception as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")
            
    def generate_dashboard(self):
        
        if not self.connected:
            messagebox.showerror("Error", "Not connected to server")
            return
        
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        try:
            
            self.dashboard_status_label.config(text="Loading dashboard...")
            self.root.update()
            
            response = requests.post(
                f"{self.server_url}/api/get_analytics",
                json={
                    "password": password,
                    "start_date": self.dashboard_start_date_var.get(),
                    "end_date": self.dashboard_end_date_var.get()
                },
                timeout=10
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    
                    for widget in self.dashboard_frame.winfo_children():
                        if widget != self.dashboard_status_label:
                            widget.destroy()
                    
                    
                    self.dashboard_status_label.pack_forget()
                    
                    
                    daily_data = data.get('daily_data', [])
                    staff_data = data.get('staff_data', [])
                    
                    if not daily_data and not staff_data:
                        ttk.Label(self.dashboard_frame, text="No data available for selected date range", font=("Arial", 12)).pack(pady=20)
                        return
                    
                    
                    if daily_data:
                        try:
                            import matplotlib.pyplot as plt
                            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
                            
                            fig, ax = plt.subplots(figsize=(10, 4))
                            dates = [item[0] for item in daily_data]
                            counts = [item[1] for item in daily_data]
                            
                            ax.plot(dates, counts, marker='o')
                            ax.set_title('Daily Attendance')
                            ax.set_xlabel('Date')
                            ax.set_ylabel('Number of Staff')
                            ax.grid(True)
                            
                            
                            plt.xticks(rotation=45)
                            plt.tight_layout()
                            
                            canvas = FigureCanvasTkAgg(fig, master=self.dashboard_frame)
                            canvas.draw()
                            canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
                        except ImportError:
                            ttk.Label(self.dashboard_frame, text="Matplotlib not installed. Cannot display charts.", foreground="red").pack(pady=10)
                    
                    
                    if staff_data:
                        staff_frame = ttk.LabelFrame(self.dashboard_frame, text="Staff Attendance Summary")
                        staff_frame.pack(fill=tk.BOTH, expand=True, pady=10)
                        
                        
                        cols = ('Staff Code', 'Name', 'Days', 'Total Hours')
                        staff_tree = ttk.Treeview(staff_frame, columns=cols, show='headings')
                        
                        for col in cols:
                            staff_tree.heading(col, text=col)
                            staff_tree.column(col, width=100)
                        
                        
                        for record in staff_data:
                            staff_tree.insert('', 'end', values=(
                                record[0],  
                                record[1],  
                                record[2],  
                                f"{record[3]:.2f}"  
                            ))
                        
                        
                        scrollbar = ttk.Scrollbar(staff_frame, orient=tk.VERTICAL, command=staff_tree.yview)
                        staff_tree.configure(yscrollcommand=scrollbar.set)
                        
                        staff_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
                        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to generate dashboard"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to generate dashboard: {str(e)}")
        finally:
            
            self.dashboard_status_label.config(text="")

    def change_admin_password(self):
        current_password = self.current_password_entry.get()
        new_password = self.new_password_entry.get()
        
        if not current_password or not new_password:
            messagebox.showerror("Error", "Please enter both current and new passwords")
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/change_admin_password",
                json={
                    "current_password": current_password,
                    "new_password": new_password
                },
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    messagebox.showinfo("Success", data.get('message', "Password changed successfully"))
                    self.current_password_entry.delete(0, tk.END)
                    self.new_password_entry.delete(0, tk.END)
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to change password"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def get_server_info(self):
        try:
            response = requests.get(
                f"{self.server_url}/api/server_info",
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    info_text = f"Server Version: {data.get('version', 'Unknown')}\n"
                    info_text += f"Message: {data.get('message', 'No message')}"
                    self.server_info_label.config(text=info_text)
                else:
                    messagebox.showerror("Error", "Server returned an error response")
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def refresh_audit_log(self):
        if not self.connected:
            messagebox.showerror("Error", "Not connected to server")
            return
        
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/get_audit_log",
                json={"password": password},
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    
                    for item in self.audit_tree.get_children():
                        self.audit_tree.delete(item)
                    
                    
                    for record in data.get('data', []):
                        self.audit_tree.insert('', 'end', values=(
                            record.get('timestamp'),
                            record.get('details')
                        ))
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to get audit log"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def edit_attendance(self):
        selected_item = self.attendance_tree.selection()
        if not selected_item:
            messagebox.showerror("Error", "Please select an attendance record to edit")
            return
        
        item = self.attendance_tree.item(selected_item[0])
        record_id = item['values'][0]
        
        dialog = AttendanceEditDialog(self.root, item['values'])
        self.root.wait_window(dialog)
        
        if dialog.result is None:
            return  
        
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/edit_attendance",
                json={
                    "password": password,
                    "record_id": record_id,
                    **dialog.result
                },
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    messagebox.showinfo("Success", data.get('message', "Attendance record updated successfully"))
                    self.refresh_attendance_data()
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to update attendance record"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def close_open_session(self):
        staff_code = simpledialog.askstring("Close Open Session", "Enter staff code:")
        if not staff_code:
            return
        
        clock_out_time = simpledialog.askstring("Close Open Session", "Enter clock out time (YYYY-MM-DD HH:MM:SS):")
        if not clock_out_time:
            return
        
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/close_open_session",
                json={
                    "password": password,
                    "staff_code": staff_code,
                    "clock_out_time": clock_out_time
                },
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    messagebox.showinfo("Success", data.get('message', "Open session closed successfully"))
                    self.refresh_attendance_data()
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to close open session"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def export_to_excel(self, selected_only=False):
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        selected_ids = []
        if selected_only:
            selected_items = self.attendance_tree.selection()
            if not selected_items:
                messagebox.showerror("Error", "Please select records to export")
                return
            
            for item in selected_items:
                selected_ids.append(self.attendance_tree.item(item)['values'][0])
        
        try:
            response = requests.post(
                f"{self.server_url}/api/generate_excel",
                json={
                    "password": password,
                    "start_date": self.start_date_var.get(),
                    "end_date": self.end_date_var.get(),
                    "selected_ids": selected_ids
                },
                timeout=30  
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    
                    excel_data = base64.b64decode(data.get('excel_data'))
                    filename = data.get('filename', 'attendance_report.xlsx')
                    
                    
                    file_path = filedialog.asksaveasfilename(
                        defaultextension=".xlsx",
                        filetypes=[("Excel files", "*.xlsx"), ("All files", "*.*")],
                        initialfile=filename
                    )
                    
                    if file_path:
                        with open(file_path, 'wb') as f:
                            f.write(excel_data)
                        messagebox.showinfo("Success", f"Excel file saved to {file_path}")
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to generate Excel file"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")

    def on_staff_selected(self, event):
        selection = self.staff_list_var.get()
        if selection:
            staff_code = selection.split(' - ')[0]
            self.payroll_staff_var.delete(0, tk.END)
            self.payroll_staff_var.insert(0, staff_code)

    def on_code_typed(self, event):
        code = self.payroll_staff_var.get().strip()
        if code:
            
            for value in self.staff_dropdown['values']:
                if value.startswith(code + " - "):
                    self.staff_list_var.set(value)
                    break

    def on_notes_staff_selected(self, event):
        selection = self.notes_staff_list_var.get()
        if selection:
            staff_code = selection.split(' - ')[0]
            self.notes_payroll_staff_var.delete(0, tk.END)
            self.notes_payroll_staff_var.insert(0, staff_code)

    def on_notes_code_typed(self, event):
        code = self.notes_payroll_staff_var.get().strip()
        if code:
            
            for value in self.notes_staff_dropdown['values']:
                if value.startswith(code + " - "):
                    self.notes_staff_list_var.set(value)
                    break

    def generate_detailed_report(self):
        """Generate detailed payroll and attendance report"""
        try:
            # Get selected staff
            staff_selection = self.payroll_staff_var.get()
            staff_code = None
            if staff_selection and staff_selection != "All Staff":
                try:
                    staff_code = staff_selection.split(' - ')[0]
                except (IndexError, AttributeError):
                    staff_code = staff_selection

            start_date = self.payroll_start_date_var.get()
            end_date = self.payroll_end_date_var.get()
            
            # Validate dates
            try:
                start_date_obj = datetime.strptime(start_date, '%Y-%m-%d')
                end_date_obj = datetime.strptime(end_date, '%Y-%m-%d')
                if start_date_obj > end_date_obj:
                    self.payroll_status.config(text="Start date cannot be after end date", foreground="red")
                    return
            except ValueError:
                self.payroll_status.config(text="Invalid date format. Use YYYY-MM-DD", foreground="red")
                return
            
            # Get admin password
            password = self.password_entry.get().strip()
            if not password:
                self.payroll_status.config(text="Admin password required", foreground="red")
                return
            
            # Show loading status
            self.payroll_status.config(text="Loading data...", foreground="blue")
            self.root.update_idletasks()
            
            # Request data from server
            payload = {
                "password": password,
                "start_date": start_date,
                "end_date": end_date
            }
            
            # Only include staff_code if a specific staff is selected
            if staff_code:
                payload["staff_code"] = staff_code
            
            print(f"DEBUG: Sending request with payload: {payload}")  # Debug output
            
            # Make API request
            response = requests.post(
                f"{self.server_url}/api/generate_detailed_report", 
                json=payload, 
                timeout=15
            )
            
            print(f"DEBUG: Response status: {response.status_code}")  # Debug output
            
            if response.status_code == 200:
                data = response.json()
                print(f"DEBUG: Response data keys: {data.keys()}")  # Debug output
                
                if data.get('success'):
                    records = data.get('data', [])
                    print(f"DEBUG: Received {len(records)} records")  # Debug output
                    
                    if records:
                        print(f"DEBUG: First record: {records[0]}")  # Debug output
                    
                    if not records:
                        self.payroll_status.config(text="No records found for selected criteria", foreground="orange")
                        return
                    
                    # Clear existing data
                    for item in self.payroll_tree.get_children():
                        self.payroll_tree.delete(item)
                    
                    # Insert new data with proper error handling
                    inserted_count = 0
                    total_net_hours = 0
                    
                    for record in records:
                        try:
                            # Extract and format values
                            rec_id = str(record.get('id', ''))
                            rec_staff_code = str(record.get('staff_code', ''))
                            rec_staff_name = str(record.get('staff_name', ''))
                            rec_date = str(record.get('date', ''))
                            
                            # Handle clock_in - could be full datetime or just time
                            clock_in_raw = record.get('clock_in', '')
                            if 'T' in str(clock_in_raw):
                                # ISO format with T
                                rec_clock_in = clock_in_raw.split('T')[1].split('.')[0] if 'T' in clock_in_raw else clock_in_raw
                            else:
                                # Already just time or other format
                                rec_clock_in = str(clock_in_raw).split(' ')[-1] if ' ' in str(clock_in_raw) else str(clock_in_raw)
                            
                            # Handle clock_out similarly
                            clock_out_raw = record.get('clock_out', '')
                            if 'T' in str(clock_out_raw):
                                rec_clock_out = clock_out_raw.split('T')[1].split('.')[0] if 'T' in clock_out_raw else clock_out_raw
                            else:
                                rec_clock_out = str(clock_out_raw).split(' ')[-1] if ' ' in str(clock_out_raw) else str(clock_out_raw)
                            
                            # Get numeric values
                            rec_hours = float(record.get('hours_worked', 0))
                            rec_break = float(record.get('break_hours', 0))
                            rec_net = float(record.get('net_hours', 0))
                            
                            # Format hours for display
                            hours_display = f"{rec_hours:.2f}"
                            break_display = f"{rec_break:.2f}"
                            net_display = f"{rec_net:.2f}"
                            
                            # Create tuple of values
                            values = (
                                rec_id,
                                rec_staff_code,
                                rec_staff_name,
                                rec_date,
                                rec_clock_in,
                                rec_clock_out,
                                hours_display,
                                break_display,
                                net_display
                            )
                            
                            print(f"DEBUG: Inserting values: {values}")  # Debug output
                            
                            # Insert into tree
                            self.payroll_tree.insert('', 'end', values=values)
                            
                            inserted_count += 1
                            total_net_hours += rec_net
                            
                        except Exception as e:
                            print(f"ERROR inserting record {record.get('id')}: {e}")
                            import traceback
                            traceback.print_exc()
                            continue
                    
                    # Force UI refresh
                    self.payroll_tree.update()
                    self.root.update_idletasks()
                    
                    print(f"DEBUG: Successfully inserted {inserted_count} records")  # Debug output
                    
                    # Update summary
                    summary_text = f"Total Records: {inserted_count} | Total Net Hours: {total_net_hours:.2f}"
                    self.payroll_summary_label.config(text=summary_text)
                    
                    # Update status
                    staff_text = f" for {staff_selection}" if staff_selection != "All Staff" else ""
                    self.payroll_status.config(
                        text=f"Loaded {inserted_count} records{staff_text}", 
                        foreground="green"
                    )
                else:
                    error_msg = data.get('message', 'Unknown error')
                    self.payroll_status.config(text=f"Error: {error_msg}", foreground="red")
            else:
                self.payroll_status.config(text=f"Server error: {response.status_code}", foreground="red")
                
        except requests.exceptions.RequestException as e:
            self.payroll_status.config(text=f"Connection error: {str(e)}", foreground="red")
            print(f"DEBUG: Connection error: {e}")
        except Exception as e:
            self.payroll_status.config(text=f"Error: {str(e)}", foreground="red")
            print(f"DEBUG: Full error: {e}")
            import traceback
            traceback.print_exc()

    def export_detailed_report(self):
        """Export the detailed payroll and attendance report to Excel"""
        try:
            # Get all data from the tree
            data = []
            for child in self.payroll_tree.get_children():
                data.append(self.payroll_tree.item(child)['values'])
            
            if not data:
                self.payroll_status.config(text="No data to export", foreground="orange")
                return
            
            # Convert to DataFrame
            df = pd.DataFrame(data, columns=[
                'ID', 'Staff Code', 'Staff Name', 'Date', 'Clock In', 
                'Clock Out', 'Hours', 'Break Hours', 'Net Hours'
            ])
            
            # Get staff selection for filename
            staff_selection = self.payroll_staff_var.get()
            staff_text = "All_Staff" if staff_selection == "All Staff" else staff_selection.replace(' - ', '_')
            
            # Get date range for filename
            start_date = self.payroll_start_date_var.get()
            end_date = self.payroll_end_date_var.get()
            
            # Ask user for save location
            filename = filedialog.asksaveasfilename(
                defaultextension=".xlsx",
                filetypes=[("Excel files", "*.xlsx"), ("All files", "*.*")],
                initialfile=f"payroll_report_{staff_text}_{start_date}_to_{end_date}.xlsx"
            )
            
            if not filename:
                return
            
            # Save to Excel
            df.to_excel(filename, index=False)
            
            # Update status
            self.payroll_status.config(text=f"Report exported to {filename}", foreground="green")
            
        except Exception as e:
            self.payroll_status.config(text=f"Error exporting report: {str(e)}", foreground="red")

    

    

    def generate_notes_report(self):
        
        if not self.connected:
            messagebox.showerror("Error", "Not connected to server")
            return
        
        password = self.password_entry.get()
        if not password:
            messagebox.showerror("Error", "Please enter admin password")
            return
        
        staff_code = self.notes_payroll_staff_var.get().strip()
        if not staff_code:
            messagebox.showerror("Error", "Please enter a staff code")
            return
        
        
        selected_questions = [q for q, var in self.question_vars.items() if var.get()]
        if not selected_questions:
            messagebox.showerror("Error", "Please select at least one question")
            return
        
        try:
            response = requests.post(
                f"{self.server_url}/api/get_attendance",
                json={
                    "password": password,
                    "start_date": self.notes_start_date_var.get(),
                    "end_date": self.notes_end_date_var.get()
                },
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    
                    for item in self.notes_tree.get_children():
                        self.notes_tree.delete(item)
                    
                    
                    filtered_data = [record for record in data.get('data', []) if record.get('staff_code') == staff_code]
                    
                    
                    for record in filtered_data:
                        notes = record.get('notes', '')
                        if notes:
                            try:
                                notes_data = json.loads(notes)
                                for question in selected_questions:
                                    if question in notes_data:
                                        self.notes_tree.insert('', 'end', values=(
                                            record.get('id'),
                                            record.get('staff_code'),
                                            record.get('name'),
                                            record.get('clock_in'),
                                            record.get('clock_out'),
                                            question,
                                            notes_data.get(question, '')
                                        ))
                            except json.JSONDecodeError:
                                
                                pass
                    
                    
                    count = len(self.notes_tree.get_children())
                    self.notes_summary_label.config(text=f"Found {count} notes entries")
                    
                    if count == 0:
                        messagebox.showinfo("Info", "No notes found for the selected criteria")
                else:
                    messagebox.showerror("Error", data.get('message', "Failed to get attendance data"))
            else:
                messagebox.showerror("Error", f"Server returned status code: {response.status_code}")
        except requests.exceptions.RequestException as e:
            messagebox.showerror("Error", f"Failed to connect to server: {str(e)}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to generate notes report: {str(e)}")

    def export_notes_to_excel(self):
        try:
            password = self.password_entry.get()
            if not password:
                messagebox.showerror("Error", "Admin password required")
                return

            staff_code = self.notes_payroll_staff_var.get().strip()
            sel_questions = [q for q, v in self.question_vars.items() if v.get()]
            start = self.notes_start_date_var.get()
            end = self.notes_end_date_var.get()

            if not staff_code or not sel_questions:
                messagebox.showerror("Error", "Select staff and questions")
                return

            # --- Fetch ---
            att_resp = requests.post(
                f"{self.server_url}/api/get_attendance",
                json={"password": password, "start_date": start, "end_date": end, "staff_code": staff_code},
                timeout=5
            )
            if not (att_resp.ok and att_resp.json().get("success")):
                messagebox.showerror("Error", "No attendance data")
                return
            records = att_resp.json().get("data", [])

            # --- Build Notes ---
            rows = []
            for rec in records:
                notes_str = rec.get("notes", "")
                if not notes_str:
                    continue
                try:
                    notes = json.loads(notes_str)
                except:
                    continue

                date_str = rec.get("clock_out", "")[:10] if rec.get("clock_out") else ""
                hours = 0
                if rec.get("clock_in") and rec.get("clock_out"):
                    try:
                        hours = (datetime.fromisoformat(rec["clock_out"]) - datetime.fromisoformat(rec["clock_in"])).total_seconds() / 3600
                    except:
                        hours = 0

                for q in sel_questions:
                    if q in notes:
                        rows.append({
                            "ID": rec.get("id"), "Staff Code": staff_code, "Name": rec.get("name"),
                            "Date": date_str, "Clock In": rec.get("clock_in"), "Clock  Out": rec.get("clock_out"),
                            "Hours": round(hours,2), "Question": q, "Answer": notes[q]
                        })

            if not rows:
                messagebox.showerror("Error", "No matching notes")
                return

            df_det = pd.DataFrame(rows)
            df_sum = df_det.groupby("Question").size().reset_index(name="Count")

            path = filedialog.asksaveasfilename(
                defaultextension=".xlsx",
                initialfile=f"Notes_{staff_code}_{start}_{end}.xlsx"
            )
            if not path:
                return

            with pd.ExcelWriter(path, engine="xlsxwriter") as writer:
                df_det.to_excel(writer, sheet_name="Details", index=False)
                ws = writer.sheets["Details"]
                hdr = writer.book.add_format({"bold":True, "fg_color":"#D7E4BC", "border":1})
                for c, col in enumerate(df_det.columns):
                    ws.write(0, c, col, hdr)

                df_sum.to_excel(writer, sheet_name="Summary", index=False)
                ws_sum = writer.sheets["Summary"]
                for c, col in enumerate(df_sum.columns):
                    ws_sum.write(0, c, col, hdr)

                # SAFE CHART
                if len(df_sum) > 0:
                    chart = writer.book.add_chart({"type": "pie"})
                    chart.add_series({
                        "categories": f"=Summary!$A$2:$A${len(df_sum)+1}",
                        "values": f"=Summary!$B$2:$B${len(df_sum)+1}"
                    })
                    ws_sum.insert_chart("D2", chart)

                pd.DataFrame(records).to_excel(writer, sheet_name="Raw", index=False)

            messagebox.showinfo("Success", f"Saved:\n{path}")

        except Exception as e:
            messagebox.showerror("Error", f"Failed: {e}")


class StaffDialog(tk.Toplevel):
    def __init__(self, parent, app_instance, staff_code=None):
        super().__init__(parent)
        self.title("Add Staff" if not staff_code else "Update Staff")
        self.geometry("500x650")
        self.resizable(False, False)

        self.app = app_instance
        self.shifts_map = {} 
        self.result = {}
        
        # Create scrollable container
        main_frame = ttk.Frame(self)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # === BASIC INFO SECTION ===
        basic_frame = ttk.LabelFrame(main_frame, text="Basic Information", padding="10")
        basic_frame.pack(fill=tk.X, pady=5)
        
        # Staff Code
        code_frame = ttk.Frame(basic_frame)
        code_frame.pack(fill=tk.X, pady=3)
        ttk.Label(code_frame, text="Staff Code:", width=15).pack(side=tk.LEFT)
        self.code_var = tk.StringVar()
        self.code_entry = ttk.Entry(code_frame, textvariable=self.code_var, width=30)
        self.code_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)

        ttk.Label(code_frame, text="Arabic Code:").pack(side=tk.LEFT, padx=5)
        self.arabic_code_var = tk.StringVar()
        self.arabic_code_entry = ttk.Entry(code_frame, textvariable=self.arabic_code_var, width=20)
        self.arabic_code_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        
        # Name
        name_frame = ttk.Frame(basic_frame)
        name_frame.pack(fill=tk.X, pady=3)
        ttk.Label(name_frame, text="Name:", width=15).pack(side=tk.LEFT)
        self.name_var = tk.StringVar()
        self.name_entry = ttk.Entry(name_frame, textvariable=self.name_var, width=30)
        self.name_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # === CONTACT INFO SECTION ===
        contact_frame = ttk.LabelFrame(main_frame, text="Contact Information", padding="10")
        contact_frame.pack(fill=tk.X, pady=5)
        
        # Phone
        phone_frame = ttk.Frame(contact_frame)
        phone_frame.pack(fill=tk.X, pady=3)
        ttk.Label(phone_frame, text="Phone:", width=15).pack(side=tk.LEFT)
        self.phone_var = tk.StringVar()
        self.phone_entry = ttk.Entry(phone_frame, textvariable=self.phone_var, width=30)
        self.phone_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # Email
        email_frame = ttk.Frame(contact_frame)
        email_frame.pack(fill=tk.X, pady=3)
        ttk.Label(email_frame, text="Email:", width=15).pack(side=tk.LEFT)
        self.email_var = tk.StringVar()
        self.email_entry = ttk.Entry(email_frame, textvariable=self.email_var, width=30)
        self.email_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # Residence
        residence_frame = ttk.Frame(contact_frame)
        residence_frame.pack(fill=tk.X, pady=3)
        ttk.Label(residence_frame, text="Residence:", width=15).pack(side=tk.LEFT)
        self.residence_var = tk.StringVar()
        self.residence_entry = ttk.Entry(residence_frame, textvariable=self.residence_var, width=30)
        self.residence_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # === WORK INFO SECTION ===
        work_frame = ttk.LabelFrame(main_frame, text="Work Information", padding="10")
        work_frame.pack(fill=tk.X, pady=5)
        
        # Hourly Rate
        rate_frame = ttk.Frame(work_frame)
        rate_frame.pack(fill=tk.X, pady=3)
        ttk.Label(rate_frame, text="Hourly Rate:", width=15).pack(side=tk.LEFT)
        self.rate_var = tk.StringVar()
        self.rate_entry = ttk.Entry(rate_frame, textvariable=self.rate_var, width=30)
        self.rate_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # === NEW: OVERTIME MULTIPLIER ===
        ot_frame = ttk.Frame(work_frame)
        ot_frame.pack(fill=tk.X, pady=3)
        ttk.Label(ot_frame, text="Overtime Rate:", width=15).pack(side=tk.LEFT)
        self.overtime_var = tk.StringVar(value="1.0")
        self.overtime_entry = ttk.Entry(ot_frame, textvariable=self.overtime_var, width=10)
        self.overtime_entry.pack(side=tk.LEFT, padx=5)
        ttk.Label(ot_frame, text="x (1.0 = normal, 1.5 = time-and-half, 2.0 = double)", 
                 foreground="gray").pack(side=tk.LEFT)
        
        # Shift
        shift_frame = ttk.Frame(work_frame)
        shift_frame.pack(fill=tk.X, pady=3)
        ttk.Label(shift_frame, text="Shift:", width=15).pack(side=tk.LEFT)
        self.shift_var = tk.StringVar()
        self.shift_dropdown = ttk.Combobox(shift_frame, textvariable=self.shift_var, width=28)
        self.shift_dropdown.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # === NOTES SECTION ===
        notes_frame = ttk.LabelFrame(main_frame, text="Notes", padding="10")
        notes_frame.pack(fill=tk.BOTH, expand=True, pady=5)
        
        self.notes_text = tk.Text(notes_frame, height=4, width=40, wrap=tk.WORD)
        self.notes_text.pack(fill=tk.BOTH, expand=True)
        
        # === BUTTONS ===
        button_frame = ttk.Frame(main_frame)
        button_frame.pack(fill=tk.X, pady=10)
        
        ttk.Button(button_frame, text="Submit", command=self.submit).pack(side=tk.RIGHT, padx=5)
        ttk.Button(button_frame, text="Cancel", command=self.cancel).pack(side=tk.RIGHT, padx=5)
        
        # Load shifts
        self.load_shifts()
        
        # Load existing data if editing
        if staff_code:
            self.code_var.set(staff_code)
            self.load_staff_data(staff_code)
            self.code_entry.config(state='readonly')
            self.arabic_code_entry.config(state='readonly')

    def load_shifts(self):
        try:
            response = requests.post(
                f"{self.app.server_url}/api/get_shifts",
                json={"password": self.app.password_entry.get()},
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    shifts = data.get('data', [])
                    self.shifts_map = {s.get('name'): s.get('id') for s in shifts}
                    self.shift_dropdown['values'] = list(self.shifts_map.keys())
        except Exception as e:
            print(f"Error loading shifts: {e}")

    def load_staff_data(self, staff_code):
        try:
            if not hasattr(self.app, 'server_url') or not hasattr(self.app, 'password_entry'):
                return

            pw = self.app.password_entry.get()
            
            response = requests.post(
                f"{self.app.server_url}/api/get_staff",
                json={"password": pw},
                timeout=5
            )
            
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    target_staff = None
                    target_code_str = str(staff_code).lower().strip()
                    
                    for staff in data.get('data', []):
                        if str(staff.get('staff_code', '')).lower().strip() == target_code_str:
                            target_staff = staff
                            break
                    
                    if target_staff:
                        self.code_var.set(target_staff.get('staff_code', ''))
                        self.arabic_code_var.set(target_staff.get('arabic_code') or '')
                        self.name_var.set(target_staff.get('name', ''))
                        self.phone_var.set(target_staff.get('phone', ''))
                        self.email_var.set(target_staff.get('email', ''))
                        self.residence_var.set(target_staff.get('residence', ''))
                        self.rate_var.set(target_staff.get('hourly_rate', 0))
                        
                        # Load overtime multiplier (default to 1.0 if not set)
                        self.overtime_var.set(target_staff.get('overtime_multiplier', 1.0))
                        
                        self.shift_var.set(target_staff.get('shift_name', ''))
                        
                        self.notes_text.delete('1.0', tk.END)
                        self.notes_text.insert('1.0', target_staff.get('notes', ''))
                        
        except Exception as e:
            print(f"Error loading staff details: {e}")

    def submit(self):
        # Validate overtime multiplier
        try:
            ot_mult = float(self.overtime_var.get())
            if ot_mult < 0:
                messagebox.showerror("Invalid Input", "Overtime rate cannot be negative")
                return
        except ValueError:
            messagebox.showerror("Invalid Input", "Overtime rate must be a number")
            return

        selected_shift_name = self.shift_var.get()
        selected_shift_id = self.shifts_map.get(selected_shift_name)

        self.result = {
            'staff_code': self.code_var.get(),
            'arabic_code': self.arabic_code_var.get(),
            'name': self.name_var.get(),
            'phone': self.phone_var.get(),
            'email': self.email_var.get(),
            'residence': self.residence_var.get(),
            'hourly_rate': float(self.rate_var.get() or 0),
            'overtime_multiplier': float(self.overtime_var.get()),
            'shift_id': selected_shift_id,
            'notes': self.notes_text.get('1.0', 'end').strip()
        }
        self.destroy()

    def cancel(self):
        self.result = None
        self.destroy()



class ShiftDialog(tk.Toplevel):
    def __init__(self, parent, initial_data=None):
        super().__init__(parent)
        self.title("Add Shift" if not initial_data else "Edit Shift")
        self.geometry("400x200")
        self.resizable(False, False)

        self.result = {}
        self.shift_id = None

        # --- Setup Frames ---
        name_frame = ttk.Frame(self)
        name_frame.pack(fill=tk.X, padx=10, pady=5)
        start_frame = ttk.Frame(self)
        start_frame.pack(fill=tk.X, padx=10, pady=5)
        end_frame = ttk.Frame(self)
        end_frame.pack(fill=tk.X, padx=10, pady=5)
        button_frame = ttk.Frame(self)
        button_frame.pack(fill=tk.X, padx=10, pady=10)

        # --- Widgets ---
        ttk.Label(name_frame, text="Shift Name:").pack(side=tk.LEFT, padx=5)
        self.name_var = tk.StringVar()
        self.name_entry = ttk.Entry(name_frame, textvariable=self.name_var, width=20)
        self.name_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

        ttk.Label(start_frame, text="Start Time:").pack(side=tk.LEFT, padx=5)
        self.start_var = tk.StringVar()
        self.start_entry = ttk.Entry(start_frame, textvariable=self.start_var, width=20)
        self.start_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

        ttk.Label(end_frame, text="End Time:").pack(side=tk.LEFT, padx=5)
        self.end_var = tk.StringVar()
        self.end_entry = ttk.Entry(end_frame, textvariable=self.end_var, width=20)
        self.end_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

        ttk.Button(button_frame, text="Submit", command=self.submit).pack(side=tk.RIGHT, padx=5)
        ttk.Button(button_frame, text="Cancel", command=self.cancel).pack(side=tk.RIGHT, padx=5)

        # --- Logic for Edit vs Add ---
        if initial_data:
            self.shift_id = initial_data.get('id')
            self.name_var.set(initial_data.get('name', ''))
            self.start_var.set(initial_data.get('start_time', ''))
            self.end_var.set(initial_data.get('end_time', ''))
        else:
            self.start_var.set("09:00")
            self.end_var.set("17:00")

    def submit(self):
        self.result = {
            'id': self.shift_id,  # Will be None for adds, or an ID for edits
            'name': self.name_var.get(),
            'start_time': self.start_var.get(),
            'end_time': self.end_var.get()
        }
        self.destroy()

    def cancel(self):
        self.result = None
        self.destroy()




class HolidayDialog(tk.Toplevel):
    def __init__(self, parent, initial_data=None):
        super().__init__(parent)
        self.title("Add Holiday" if not initial_data else "Edit Holiday")
        self.geometry("400x250")
        self.resizable(False, False)

        self.result = {}
        self.holiday_id = None

        # --- Setup Frames ---
        date_frame = ttk.Frame(self)
        date_frame.pack(fill=tk.X, padx=10, pady=5)
        name_frame = ttk.Frame(self)
        name_frame.pack(fill=tk.X, padx=10, pady=5)
        paid_frame = ttk.Frame(self)
        paid_frame.pack(fill=tk.X, padx=10, pady=5)
        button_frame = ttk.Frame(self)
        button_frame.pack(fill=tk.X, padx=10, pady=10)

        # --- Widgets ---
        ttk.Label(date_frame, text="Date:").pack(side=tk.LEFT, padx=5)
        self.date_var = tk.StringVar()
        self.date_entry = ttk.Entry(date_frame, textvariable=self.date_var, width=20)
        self.date_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

        ttk.Label(name_frame, text="Holiday Name:").pack(side=tk.LEFT, padx=5)
        self.name_var = tk.StringVar()
        self.name_entry = ttk.Entry(name_frame, textvariable=self.name_var, width=20)
        self.name_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

        self.paid_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(paid_frame, text="Paid Holiday", variable=self.paid_var).pack(side=tk.LEFT, padx=5)

        ttk.Button(button_frame, text="Submit", command=self.submit).pack(side=tk.RIGHT, padx=5)
        ttk.Button(button_frame, text="Cancel", command=self.cancel).pack(side=tk.RIGHT, padx=5)

        # --- Logic for Edit vs Add ---
        if initial_data:
            self.holiday_id = initial_data.get('id')
            self.date_var.set(initial_data.get('date', ''))
            self.name_var.set(initial_data.get('name', ''))
            self.paid_var.set(initial_data.get('paid', True))
        else:
            today = datetime.now().strftime('%Y-%m-%d')
            self.date_var.set(today)

    def submit(self):
        self.result = {
            'id': self.holiday_id, # Will be None for adds, or an ID for edits
            'date': self.date_var.get(),
            'name': self.name_var.get(),
            'paid': self.paid_var.get()
        }
        self.destroy()

    def cancel(self):
        self.result = None
        self.destroy()


class AttendanceEditDialog(tk.Toplevel):
    def __init__(self, parent, record_data):
        super().__init__(parent)
        self.title("Edit Attendance Record")
        self.geometry("400x250")
        self.resizable(False, False)
        
        self.result = {}
        
        
        clock_in_frame = ttk.Frame(self)
        clock_in_frame.pack(fill=tk.X, padx=10, pady=5)
        
        clock_out_frame = ttk.Frame(self)
        clock_out_frame.pack(fill=tk.X, padx=10, pady=5)
        
        button_frame = ttk.Frame(self)
        button_frame.pack(fill=tk.X, padx=10, pady=10)
        
        
        ttk.Label(clock_in_frame, text="Clock In:").pack(side=tk.LEFT, padx=5)
        self.clock_in_var = tk.StringVar()
        self.clock_in_entry = ttk.Entry(clock_in_frame, textvariable=self.clock_in_var, width=20)
        self.clock_in_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        
        
        ttk.Label(clock_out_frame, text="Clock Out:").pack(side=tk.LEFT, padx=5)
        self.clock_out_var = tk.StringVar()
        self.clock_out_entry = ttk.Entry(clock_out_frame, textvariable=self.clock_out_var, width=20)
        self.clock_out_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        
        
        ttk.Button(button_frame, text="Submit", command=self.submit).pack(side=tk.RIGHT, padx=5)
        ttk.Button(button_frame, text="Cancel", command=self.cancel).pack(side=tk.RIGHT, padx=5)
        
        
        self.clock_in_var.set(record_data[3])  
        self.clock_out_var.set(record_data[4])  

    def submit(self):
        self.result = {
            'clock_in': self.clock_in_var.get(),
            'clock_out': self.clock_out_var.get()
        }
        self.destroy()

    def cancel(self):
        self.result = None
        self.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = AttendanceClient(root)
    root.mainloop()
