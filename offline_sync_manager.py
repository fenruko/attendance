"""
Comprehensive Offline Synchronization Manager
Handles local data storage, background sync, conflict resolution, and credential caching
"""

import os
import json
import sqlite3
import threading
import time
import hashlib
from datetime import datetime
from pathlib import Path
import requests
from typing import Dict, List, Any, Optional, Tuple

class OfflineSyncManager:
    """Manages offline capabilities and automatic synchronization"""
    
    def __init__(self, client_name: str = "default_client"):
        """
        Initialize offline sync manager
        
        Args:
            client_name: Unique identifier for this client instance
        """
        # Create hidden data directory
        self.hidden_dir = Path.home() / '.local' / 'share' / 'crm_offline'
        if not self.hidden_dir.exists():
            self.hidden_dir.mkdir(parents=True, exist_ok=True)
        
        # Client-specific directory
        self.client_dir = self.hidden_dir / client_name
        self.client_dir.mkdir(parents=True, exist_ok=True)
        
        # Database path
        self.db_path = self.client_dir / 'offline_data.db'
        self.changes_log_path = self.client_dir / 'pending_changes.json'
        self.credentials_path = self.client_dir / 'credentials.json'
        
        # Initialize database
        self._init_database()
        
        # Sync status
        self.syncing = False
        self.last_sync_time = None
        self.sync_interval = 30  # Seconds between background syncs
        self.sync_thread = None
        self.sync_active = False
        
    def _init_database(self):
        """Initialize SQLite database with required tables"""
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()
            
            # Staff data table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS staff (
                    id INTEGER PRIMARY KEY,
                    staff_code TEXT UNIQUE,
                    name TEXT,
                    phone TEXT,
                    email TEXT,
                    residence TEXT,
                    hourly_rate REAL,
                    shift_id INTEGER,
                    arabic_code TEXT,
                    notes TEXT,
                    created_at TIMESTAMP,
                    updated_at TIMESTAMP
                )
            ''')
            
            # Products table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY,
                    name TEXT,
                    arabic_name TEXT,
                    brand TEXT,
                    arabic_brand TEXT,
                    barcode TEXT UNIQUE,
                    sku TEXT,
                    category_id INTEGER,
                    ingredients TEXT,
                    arabic_ingredients TEXT,
                    notes TEXT,
                    arabic_notes TEXT,
                    language TEXT,
                    created_at TIMESTAMP,
                    updated_at TIMESTAMP
                )
            ''')
            
            # Product images table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS product_images (
                    id INTEGER PRIMARY KEY,
                    product_id INTEGER,
                    image_data BLOB,
                    is_primary BOOLEAN DEFAULT 0,
                    created_at TIMESTAMP,
                    FOREIGN KEY (product_id) REFERENCES products(id)
                )
            ''')
            
            # Categories table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS categories (
                    id INTEGER PRIMARY KEY,
                    name_ar TEXT,
                    name_en TEXT,
                    description TEXT,
                    created_at TIMESTAMP,
                    updated_at TIMESTAMP
                )
            ''')
            
            # Q&A cache table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS qa_cache (
                    id INTEGER PRIMARY KEY,
                    product_id INTEGER,
                    question TEXT,
                    answer TEXT,
                    search_hash TEXT UNIQUE,
                    created_at TIMESTAMP
                )
            ''')
            
            # Attendance records (local cache)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS attendance (
                    id INTEGER PRIMARY KEY,
                    staff_code TEXT,
                    name TEXT,
                    clock_in TEXT,
                    clock_out TEXT,
                    notes TEXT,
                    session_type TEXT,
                    synced BOOLEAN DEFAULT 0,
                    server_id INTEGER,
                    created_at TIMESTAMP,
                    updated_at TIMESTAMP
                )
            ''')
            
            # Pending changes log
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS pending_changes (
                    id INTEGER PRIMARY KEY,
                    change_type TEXT,
                    table_name TEXT,
                    record_id INTEGER,
                    operation TEXT,
                    data TEXT,
                    timestamp TIMESTAMP,
                    synced BOOLEAN DEFAULT 0
                )
            ''')
            
            # Sync conflicts log
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS sync_conflicts (
                    id INTEGER PRIMARY KEY,
                    table_name TEXT,
                    record_id INTEGER,
                    local_data TEXT,
                    server_data TEXT,
                    resolution TEXT,
                    resolved_at TIMESTAMP
                )
            ''')
            
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"[ERROR] Failed to initialize database: {e}")
    
    def cache_credentials(self, username: str, password: str) -> bool:
        """
        Cache user credentials securely
        
        Args:
            username: Username to cache
            password: Password to cache
            
        Returns:
            True if successful, False otherwise
        """
        try:
            credentials = {
                'username': username,
                'password': hashlib.sha256(password.encode()).hexdigest(),
                'timestamp': datetime.now().isoformat()
            }
            
            # Write with restricted permissions (0o600)
            with open(self.credentials_path, 'w') as f:
                json.dump(credentials, f)
            
            # Set file permissions to owner-only
            os.chmod(self.credentials_path, 0o600)
            return True
        except Exception as e:
            print(f"[ERROR] Failed to cache credentials: {e}")
            return False
    
    def get_cached_credentials(self) -> Optional[Dict[str, str]]:
        """
        Retrieve cached credentials
        
        Returns:
            Dict with cached username and hashed password, or None if not available
        """
        try:
            if self.credentials_path.exists():
                with open(self.credentials_path, 'r') as f:
                    return json.load(f)
        except Exception as e:
            print(f"[ERROR] Failed to retrieve cached credentials: {e}")
        return None
    
    def log_change(self, table_name: str, operation: str, record_id: int, data: Dict) -> bool:
        """
        Log a pending change (insert, update, delete)
        
        Args:
            table_name: Name of the table being modified
            operation: 'insert', 'update', or 'delete'
            record_id: ID of the record
            data: Data being written
            
        Returns:
            True if logged successfully
        """
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO pending_changes 
                (change_type, table_name, record_id, operation, data, timestamp, synced)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                'local_change',
                table_name,
                record_id,
                operation,
                json.dumps(data),
                datetime.now().isoformat(),
                0
            ))
            
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            print(f"[ERROR] Failed to log change: {e}")
            return False
    
    def cache_staff(self, staff_data: List[Dict]) -> bool:
        """Cache staff data locally"""
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()
            
            cursor.execute('DELETE FROM staff')  # Clear existing
            
            for staff in staff_data:
                cursor.execute('''
                    INSERT INTO staff 
                    (id, staff_code, name, phone, email, residence, hourly_rate, 
                     shift_id, arabic_code, notes, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    staff.get('id'),
                    staff.get('staff_code'),
                    staff.get('name'),
                    staff.get('phone'),
                    staff.get('email'),
                    staff.get('residence'),
                    staff.get('hourly_rate'),
                    staff.get('shift_id'),
                    staff.get('arabic_code'),
                    staff.get('notes'),
                    staff.get('created_at', datetime.now().isoformat()),
                    staff.get('updated_at', datetime.now().isoformat())
                ))
            
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            print(f"[ERROR] Failed to cache staff: {e}")
            return False
    
    def get_cached_staff(self) -> List[Dict]:
        """Retrieve cached staff"""
        try:
            conn = sqlite3.connect(str(self.db_path))
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            cursor.execute('SELECT * FROM staff')
            staff_data = [dict(row) for row in cursor.fetchall()]
            
            conn.close()
            return staff_data
        except Exception as e:
            print(f"[ERROR] Failed to get cached staff: {e}")
            return []
    
    def cache_products(self, products: List[Dict]) -> bool:
        """Cache product data locally"""
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()
            
            cursor.execute('DELETE FROM products')  # Clear existing
            
            for product in products:
                cursor.execute('''
                    INSERT INTO products
                    (id, name, arabic_name, brand, arabic_brand, barcode, sku, 
                     category_id, ingredients, arabic_ingredients, notes, arabic_notes,
                     language, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    product.get('id'),
                    product.get('name'),
                    product.get('arabic_name'),
                    product.get('brand'),
                    product.get('arabic_brand'),
                    product.get('barcode'),
                    product.get('sku'),
                    product.get('category_id'),
                    product.get('ingredients'),
                    product.get('arabic_ingredients'),
                    product.get('notes'),
                    product.get('arabic_notes'),
                    product.get('language'),
                    product.get('created_at', datetime.now().isoformat()),
                    product.get('updated_at', datetime.now().isoformat())
                ))
            
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            print(f"[ERROR] Failed to cache products: {e}")
            return False
    
    def get_cached_products(self, search_term: str = '') -> List[Dict]:
        """Get cached products with optional search"""
        try:
            conn = sqlite3.connect(str(self.db_path))
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            if search_term:
                search = f"%{search_term}%"
                cursor.execute('''
                    SELECT * FROM products 
                    WHERE name LIKE ? OR barcode LIKE ? OR sku LIKE ?
                ''', (search, search, search))
            else:
                cursor.execute('SELECT * FROM products')
            
            products = [dict(row) for row in cursor.fetchall()]
            conn.close()
            return products
        except Exception as e:
            print(f"[ERROR] Failed to get cached products: {e}")
            return []
    
    def cache_categories(self, categories: List[Dict]) -> bool:
        """Cache category data locally"""
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()
            
            cursor.execute('DELETE FROM categories')
            
            for category in categories:
                cursor.execute('''
                    INSERT INTO categories
                    (id, name_ar, name_en, description, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (
                    category.get('id'),
                    category.get('name_ar'),
                    category.get('name_en'),
                    category.get('description'),
                    category.get('created_at', datetime.now().isoformat()),
                    category.get('updated_at', datetime.now().isoformat())
                ))
            
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            print(f"[ERROR] Failed to cache categories: {e}")
            return False
    
    def get_cached_categories(self) -> List[Dict]:
        """Retrieve cached categories"""
        try:
            conn = sqlite3.connect(str(self.db_path))
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            cursor.execute('SELECT * FROM categories')
            categories = [dict(row) for row in cursor.fetchall()]
            
            conn.close()
            return categories
        except Exception as e:
            print(f"[ERROR] Failed to get cached categories: {e}")
            return []
    
    def cache_qa(self, product_id: int, question: str, answer: str) -> bool:
        """Cache Q&A response locally for basic search"""
        try:
            search_hash = hashlib.md5(f"{product_id}:{question}".encode()).hexdigest()
            
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT OR REPLACE INTO qa_cache
                (product_id, question, answer, search_hash, created_at)
                VALUES (?, ?, ?, ?, ?)
            ''', (product_id, question, answer, search_hash, datetime.now().isoformat()))
            
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            print(f"[ERROR] Failed to cache Q&A: {e}")
            return False
    
    def search_qa(self, query: str) -> List[Dict]:
        """Basic Q&A search in local cache"""
        try:
            conn = sqlite3.connect(str(self.db_path))
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            search = f"%{query}%"
            cursor.execute('''
                SELECT * FROM qa_cache
                WHERE question LIKE ? OR answer LIKE ?
                LIMIT 20
            ''', (search, search))
            
            results = [dict(row) for row in cursor.fetchall()]
            conn.close()
            return results
        except Exception as e:
            print(f"[ERROR] Failed to search Q&A: {e}")
            return []
    
    def record_attendance(self, staff_code: str, name: str, clock_in: str, 
                         clock_out: str = None, notes: str = '') -> bool:
        """Record attendance locally"""
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO attendance
                (staff_code, name, clock_in, clock_out, notes, synced, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                staff_code,
                name,
                clock_in,
                clock_out,
                notes,
                0,  # Mark as not synced
                datetime.now().isoformat(),
                datetime.now().isoformat()
            ))
            
            conn.commit()
            conn.close()
            
            # Log the change
            self.log_change('attendance', 'insert', cursor.lastrowid, {
                'staff_code': staff_code,
                'name': name,
                'clock_in': clock_in,
                'clock_out': clock_out,
                'notes': notes
            })
            
            return True
        except Exception as e:
            print(f"[ERROR] Failed to record attendance: {e}")
            return False
    
    def get_unsynced_attendance(self) -> List[Dict]:
        """Get attendance records that haven't been synced"""
        try:
            conn = sqlite3.connect(str(self.db_path))
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            cursor.execute('SELECT * FROM attendance WHERE synced = 0')
            records = [dict(row) for row in cursor.fetchall()]
            
            conn.close()
            return records
        except Exception as e:
            print(f"[ERROR] Failed to get unsynced attendance: {e}")
            return []
    
    def get_pending_changes(self) -> List[Dict]:
        """Get all pending changes waiting to be synced"""
        try:
            conn = sqlite3.connect(str(self.db_path))
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            cursor.execute('SELECT * FROM pending_changes WHERE synced = 0 ORDER BY timestamp')
            changes = [dict(row) for row in cursor.fetchall()]
            
            conn.close()
            return changes
        except Exception as e:
            print(f"[ERROR] Failed to get pending changes: {e}")
            return []
    
    def cache_questions_tree(self, questions_tree: List[Dict]) -> bool:
        """Cache questions tree for offline use"""
        try:
            cache_file = self.client_dir / 'questions_cache.json'
            with open(cache_file, 'w', encoding='utf-8') as f:
                json.dump(questions_tree, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            print(f"[ERROR] Failed to cache questions: {e}")
            return False

    def get_cached_questions(self) -> List[Dict]:
        """Retrieve cached questions tree"""
        try:
            cache_file = self.client_dir / 'questions_cache.json'
            if cache_file.exists():
                with open(cache_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
        except Exception as e:
            print(f"[ERROR] Failed to get cached questions: {e}")
        return []

    def sync_changes(self, server_url: str, auth_headers: Dict = None) -> Tuple[bool, str]:
        """
        Synchronize pending changes with server
        
        Args:
            server_url: Server base URL
            auth_headers: Optional authentication headers
            
        Returns:
            Tuple of (success: bool, message: str)
        """
        if self.syncing:
            return False, "Sync already in progress"
        
        self.syncing = True
        try:
            pending = self.get_pending_changes()
            
            if not pending:
                return True, "No changes to sync"
            
            synced_count = 0
            errors = []
            
            for change in pending:
                try:
                    result = self._sync_single_change(server_url, change, auth_headers)
                    if result:
                        self._mark_change_synced(change['id'])
                        synced_count += 1
                    else:
                        errors.append(f"Failed to sync {change['table_name']}")
                except Exception as e:
                    errors.append(str(e))
            
            message = f"Synced {synced_count} of {len(pending)} changes"
            if errors:
                message += f" ({len(errors)} errors)"
            
            self.last_sync_time = datetime.now()
            return len(errors) == 0, message
            
        finally:
            self.syncing = False
    
    def _sync_single_change(self, server_url: str, change: Dict, 
                           auth_headers: Dict = None) -> bool:
        """Sync a single change to the server"""
        try:
            headers = auth_headers or {}
            
            # Prepare payload
            payload = {
                'table': change['table_name'],
                'operation': change['operation'],
                'data': json.loads(change['data']),
                'timestamp': change['timestamp']
            }
            
            # Send to server
            response = requests.post(
                f"{server_url}/api/sync_offline_change",
                json=payload,
                headers=headers,
                timeout=10
            )
            
            return response.status_code == 200 and response.json().get('success')
        except Exception as e:
            print(f"[ERROR] Failed to sync change: {e}")
            return False
    
    def _mark_change_synced(self, change_id: int):
        """Mark a change as synced"""
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()
            
            cursor.execute(
                'UPDATE pending_changes SET synced = 1 WHERE id = ?',
                (change_id,)
            )
            
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"[ERROR] Failed to mark change synced: {e}")
    
    def start_background_sync(self, server_url: str, auth_headers: Dict = None):
        """
        Start automatic background synchronization
        
        Args:
            server_url: Server base URL
            auth_headers: Authentication headers
        """
        if self.sync_active:
            return
        
        self.sync_active = True
        
        def sync_loop():
            while self.sync_active:
                try:
                    if not self.syncing:
                        self.sync_changes(server_url, auth_headers)
                    time.sleep(self.sync_interval)
                except Exception as e:
                    print(f"[ERROR] Background sync error: {e}")
                    time.sleep(self.sync_interval)
        
        self.sync_thread = threading.Thread(target=sync_loop, daemon=True)
        self.sync_thread.start()
    
    def stop_background_sync(self):
        """Stop automatic background synchronization"""
        self.sync_active = False
        if self.sync_thread:
            self.sync_thread.join(timeout=5)
    
    def cleanup_synced_data(self):
        """Remove offline files after successful sync"""
        try:
            # Delete pending changes that have been synced
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()
            cursor.execute('DELETE FROM pending_changes WHERE synced = 1')
            conn.commit()
            conn.close()
            
            # Check if there are remaining changes
            pending = self.get_pending_changes()
            if not pending:
                # No more changes, can clean up
                print("[INFO] All changes synced, cleaning up offline data")
                return True
            
            return False
        except Exception as e:
            print(f"[ERROR] Failed to cleanup synced data: {e}")
            return False
    
    def get_sync_status(self) -> Dict:
        """Get current sync status"""
        pending_changes = self.get_pending_changes()
        return {
            'syncing': self.syncing,
            'last_sync': self.last_sync_time.isoformat() if self.last_sync_time else None,
            'pending_changes': len(pending_changes),
            'background_sync_active': self.sync_active
        }
    
    def cache_product_image(self, product_id: int, image_id: int, image_data: bytes, 
                            is_primary: bool = False) -> bool:
        """Cache product image locally"""
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT OR REPLACE INTO product_images
                (product_id, image_data, is_primary, created_at)
                VALUES (?, ?, ?, ?)
            ''', (product_id, image_data, is_primary, datetime.now().isoformat()))
            
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            print(f"[ERROR] Failed to cache product image: {e}")
            return False
    
    def get_cached_product_images(self, product_id: int) -> List[Tuple[int, bytes]]:
        """Get cached product images"""
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()
            
            cursor.execute(
                'SELECT id, image_data FROM product_images WHERE product_id = ?',
                (product_id,)
            )
            
            images = [(row[0], row[1]) for row in cursor.fetchall()]
            conn.close()
            return images
        except Exception as e:
            print(f"[ERROR] Failed to get cached product images: {e}")
            return []
    
    def resolve_conflict(self, table_name: str, record_id: int, 
                        local_data: Dict, server_data: Dict, 
                        resolution: str = 'server') -> bool:
        """Record and resolve a sync conflict
        
        Args:
            table_name: Table with conflict
            record_id: Record ID
            local_data: Local version
            server_data: Server version
            resolution: 'server' to use server data, 'local' to keep local
            
        Returns:
            True if conflict recorded successfully
        """
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO sync_conflicts
                (table_name, record_id, local_data, server_data, resolution, resolved_at)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (
                table_name,
                record_id,
                json.dumps(local_data),
                json.dumps(server_data),
                resolution,
                datetime.now().isoformat()
            ))
            
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            print(f"[ERROR] Failed to resolve conflict: {e}")
            return False
    
    def get_conflicts(self) -> List[Dict]:
        """Get all recorded conflicts"""
        try:
            conn = sqlite3.connect(str(self.db_path))
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            cursor.execute('SELECT * FROM sync_conflicts ORDER BY resolved_at DESC')
            conflicts = [dict(row) for row in cursor.fetchall()]
            
            conn.close()
            return conflicts
        except Exception as e:
            print(f"[ERROR] Failed to get conflicts: {e}")
            return []
    
    def is_online(self, server_url: str) -> bool:
        """Check if server is reachable
        
        Args:
            server_url: Server URL to check
            
        Returns:
            True if server is reachable
        """
        try:
            response = requests.head(f"{server_url}/api/health", timeout=5)
            return response.status_code == 200
        except Exception:
            return False
    
    def get_database_size(self) -> int:
        """Get size of offline database in bytes"""
        try:
            return os.path.getsize(str(self.db_path))
        except Exception as e:
            print(f"[ERROR] Failed to get database size: {e}")
            return 0
    
    def export_offline_data(self, export_path: Path) -> bool:
        """Export offline data to a file for backup or transfer
        
        Args:
            export_path: Path to export to
            
        Returns:
            True if export successful
        """
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()
            
            # Get all data from important tables
            export_data = {
                'timestamp': datetime.now().isoformat(),
                'staff': [],
                'products': [],
                'categories': [],
                'attendance': [],
                'pending_changes': [],
                'conflicts': []
            }
            
            # Staff
            cursor.execute('SELECT * FROM staff')
            for row in cursor.fetchall():
                export_data['staff'].append(dict(row) if isinstance(row, sqlite3.Row) else row)
            
            # Products
            cursor.execute('SELECT * FROM products')
            for row in cursor.fetchall():
                export_data['products'].append(dict(row) if isinstance(row, sqlite3.Row) else row)
            
            # Categories
            cursor.execute('SELECT * FROM categories')
            for row in cursor.fetchall():
                export_data['categories'].append(dict(row) if isinstance(row, sqlite3.Row) else row)
            
            # Attendance
            cursor.execute('SELECT * FROM attendance WHERE synced = 0')
            for row in cursor.fetchall():
                export_data['attendance'].append(dict(row) if isinstance(row, sqlite3.Row) else row)
            
            # Pending changes
            cursor.execute('SELECT * FROM pending_changes WHERE synced = 0')
            for row in cursor.fetchall():
                export_data['pending_changes'].append(dict(row) if isinstance(row, sqlite3.Row) else row)
            
            # Conflicts
            cursor.execute('SELECT * FROM sync_conflicts')
            for row in cursor.fetchall():
                export_data['conflicts'].append(dict(row) if isinstance(row, sqlite3.Row) else row)
            
            conn.close()
            
            # Write to file
            with open(export_path, 'w') as f:
                json.dump(export_data, f, indent=2, default=str)
            
            return True
        except Exception as e:
            print(f"[ERROR] Failed to export offline data: {e}")
            return False
    
    def clear_offline_data(self) -> bool:
        """Clear all offline data (for testing or reset)
        
        Returns:
            True if cleared successfully
        """
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()
            
            # Clear all tables
            tables = ['staff', 'products', 'product_images', 'categories', 
                      'qa_cache', 'attendance', 'pending_changes', 'sync_conflicts']
            
            for table in tables:
                cursor.execute(f'DELETE FROM {table}')
            
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            print(f"[ERROR] Failed to clear offline data: {e}")
            return False
