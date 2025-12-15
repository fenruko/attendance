# product_scanner.py
# Self-contained product OCR + DB + QA module
# Drop this file beside your server.py and import/register its blueprint there.

import os, io, json, re, sqlite3, base64
from flask import Blueprint, request, jsonify, current_app, send_file
from PIL import Image
import pytesseract
from langdetect import detect, DetectorFactory
from datetime import datetime
import time
import re

# ============================================
# AI MODEL & TRAINING DATA
# ============================================

# Try to import sentence_transformers with error handling
try:
    from sentence_transformers import SentenceTransformer
    import numpy as np
    SENTENCE_TRANSFORMERS_AVAILABLE = True
    print("Sentence transformers loaded successfully")
except (ImportError, OSError) as e:
    print(f"Warning: Could not load sentence transformers: {e}")
    print("Product search will use basic text matching instead of semantic search")
    SENTENCE_TRANSFORMERS_AVAILABLE = False

# Initialize model only if available
model = None
if SENTENCE_TRANSFORMERS_AVAILABLE:
    try:
        # Initialize once (downloads ~100MB model first time)
        # This model is "trained" via the corpus we build dynamically below
        import os
        model_path = os.path.join(os.path.dirname(__file__), 'all-MiniLM-L6-v2')
        if not os.path.exists(model_path):
            model = SentenceTransformer('all-MiniLM-L6-v2')
        else:
            from sentence_transformers import SentenceTransformer
            model = SentenceTransformer(model_path)
        print("Sentence transformer model loaded successfully")
    except Exception as e:
        print(f"Warning: Could not load sentence transformer model: {e}")
        print("Product search will use basic text matching instead of semantic search")
        SENTENCE_TRANSFORMERS_AVAILABLE = False

# --- 1. Arabic Normalization Engine ---
def normalize_text(text):
    """
    Normalizes Arabic and English text for better matching.
    Unifies Alif, Ya, Ta-Marbuta, and lowercases English.
    """
    if not text: return ""
    text = str(text).lower()
    
    # Arabic Normalization Rules
    text = re.sub(r"[أإآ]", "ا", text)  # Unify Alifs
    text = re.sub(r"ة", "ه", text)      # Ta-Marbuta to Ha
    text = re.sub(r"ى", "ي", text)      # Alif Maqsura to Ya
    text = re.sub(r"ؤ", "و", text)
    text = re.sub(r"ئ", "ي", text)
    
    # Remove special characters/diacritics (Tashkeel) if present
    text = re.sub(r"[\u064B-\u065F]", "", text) 
    
    return text

# --- 2. Expanded Training Data (Mappings) ---

# Maps user symptoms/requests to specific Category Keywords
SYMPTOM_MAPPINGS = {
    # Symptoms -> Category Intent
    'itch': 'sensitive skin',
    'itching': 'sensitive skin',
    'haka': 'sensitive skin',
    'حكه': 'بشرة حساسة',
    'هرش': 'بشرة حساسة',
    
    'dandruff': 'hair care',
    'flakes': 'hair care',
    'qishra': 'hair care',
    'قشره': 'عناية بالشعر',
    
    'pimple': 'acne',
    'breakout': 'acne',
    'zits': 'acne',
    'hab': 'acne',
    'حبوب': 'حب الشباب',
    'بثور': 'حب الشباب',
    
    'wrinkle': 'anti-aging',
    'lines': 'anti-aging',
    'aging': 'anti-aging',
    'kabar': 'anti-aging',
    'تجاعيد': 'مضاد شيخوخة',
    'عجز': 'مضاد شيخوخة',
    'خطوط': 'مضاد شيخوخة',
    
    'dark': 'brightening',
    'pigment': 'brightening',
    'spot': 'brightening',
    'tasabogh': 'brightening',
    'تصبغ': 'تفتيح',
    'بقع': 'تفتيح',
    'سمار': 'تفتيح',
    'سواد': 'تفتيح',
    
    'burn': 'sunscreen',
    'sun': 'sunscreen',
    'uv': 'sunscreen',
    'shams': 'sunscreen',
    'شمس': 'واقي شمس',
    'حرق': 'واقي شمس',
}

CATEGORY_KEYWORDS = {
    # English
    'sunscreen': ['sunscreen', 'sunblock', 'spf', 'uv', 'sun protection', 'photoderm', 'anthelios'],
    'acne': ['acne', 'pimple', 'blemish', 'breakout', 'sebum', 'pore', 'blackhead', 'effaclar'],
    'moisturizer': ['moisturizer', 'hydrating', 'hydration', 'dry skin', 'lotion', 'cream', 'emollient', 'balm'],
    'anti-aging': ['anti-aging', 'wrinkle', 'firming', 'lift', 'collagen', 'retinol', 'age', 'fine lines'],
    'hair care': ['hair', 'shampoo', 'conditioner', 'scalp', 'dandruff', 'loss', 'alopecia', 'keratin'],
    'pain relief': ['pain', 'relief', 'ache', 'muscle', 'joint', 'gel', 'analgesic', 'voltaren'],
    'brightening': ['brightening', 'whitening', 'glow', 'radiance', 'pigment', 'spot', 'vit c'],
    'sensitive skin': ['sensitive', 'calming', 'soothing', 'redness', 'rosacea', 'intolerant', 'atopic'],
    'cleanser': ['cleanser', 'wash', 'scrub', 'soap', 'micellar', 'foam', 'gel moussant'],
    
    # Arabic (Normalized)
    'واقي شمس': ['واقي', 'شمس', 'صن بلوك', 'حمايه', 'spf'],
    'حب الشباب': ['حب', 'شباب', 'بثور', 'دهنيه', 'مسام', 'رؤوس', 'سوداء'],
    'مرطب': ['مرطب', 'ترطيب', 'جفاف', 'كريم', 'لوشن', 'بشره جافه'],
    'مضاد شيخوخة': ['تجاعيد', 'شد', 'نضاره', 'شيخوخه', 'خطوط', 'سن'],
    'عناية بالشعر': ['شعر', 'شامبو', 'بلسم', 'تساقط', 'قشره', 'فراغات', 'تقصف'],
    'ألم': ['الم', 'وجع', 'مسكن', 'عضلات', 'مفاصل', 'ظهر'],
    'تفتيح': ['تفتيح', 'تبييض', 'بقع', 'داكنه', 'هالات', 'نضاره'],
    'بشرة حساسة': ['حساسه', 'تهيج', 'احمرار', 'التهاب', 'حكه'],
    'غسول': ['غسول', 'منظف', 'صابون', 'فوم', 'مقشر'],
}

INGREDIENT_KEYWORDS = {
    # English
    'panthenol', 'niacinamide', 'retinol', 'hyaluronic', 'salicylic', 'glycolic',
    'vitamin c', 'vitamin e', 'zinc', 'titanium', 'benzoyl', 'ceramide',
    'peptides', 'collagen', 'aloe', 'tea tree', 'glycerin', 'urea', 'caffeine',
    'shea butter', 'argan', 'keratin', 'biotin', 'selenium',
    
    # Arabic
    'بانثينول', 'نياسيناميد', 'ريتينول', 'هيالورونيك', 'ساليسيليك', 'جليكوليك',
    'فيتامين سي', 'فيتامين ج', 'فيتامين ه', 'زنك', 'تيتانيوم', 'سيراميد',
    'كولاجين', 'الوفيرا', 'شاي اخضر', 'جلسرين', 'يوريا', 'كافيين',
    'زبده شيا', 'ارجان', 'كيراتين', 'بيوتين'
}

# --- 3. Enhanced Semantic Search ---

def semantic_search_products(query, limit=10):
    """
    Semantic search that builds a rich context for every product including
    its Category, Name (Ar/En), Brand, and Ingredients.
    Falls back to basic text search if sentence_transformers is not available.
    """
    conn = get_conn()
    c = conn.cursor()
    
    # JOIN with categories to get the category name for training context
    query_sql = """
        SELECT p.*, 
               c.name_en as cat_name_en, 
               c.name_ar as cat_name_ar 
        FROM products p
        LEFT JOIN product_categories c ON p.category_id = c.id
    """
    c.execute(query_sql)
    products = [dict(row) for row in c.fetchall()]
    
    if not products:
        conn.close()
        return []
    
    # If sentence_transformers is not available, use basic text matching
    if not SENTENCE_TRANSFORMERS_AVAILABLE or model is None:
        return basic_text_search(query, products, limit)
    
    # Build the "Training Corpus" dynamically
    # This teaches the model what each product "Is"
    corpus = []
    for p in products:
        # Construct a descriptive paragraph for the AI
        context = (
            f"Product Name: {p.get('name', '')} {p.get('arabic_name', '')}. "
            f"Brand: {p.get('brand', '')} {p.get('arabic_brand', '')}. "
            f"Category: {p.get('cat_name_en', '')} {p.get('cat_name_ar', '')}. "
            f"Ingredients: {p.get('ingredients', '')} {p.get('arabic_ingredients', '')}. "
            f"Description: {p.get('notes', '')} {p.get('arabic_notes', '')}. "
            f"OCR Text: {p.get('raw_text', '')}"
        )
        corpus.append(context)
    
    # Encode user query
    query_embedding = model.encode(query, convert_to_tensor=True)
    
    # Encode corpus (products)
    corpus_embeddings = model.encode(corpus, convert_to_tensor=True)
    
    # Compute similarity
    from sentence_transformers import util
    scores = util.cos_sim(query_embedding, corpus_embeddings)[0]
    
    # Get top results
    top_results = scores.topk(k=min(limit, len(products)))
    
    results = []
    for score, idx in zip(top_results.values, top_results.indices):
        if score > 0.25:  # Relevance Threshold
            product = products[idx]
            product['relevance_score'] = float(score)
            
            # Fetch images
            c.execute("SELECT * FROM product_images WHERE product_id = ?", (product['id'],))
            product['images'] = [dict(row) for row in c.fetchall()]
            
            results.append(product)
    
    conn.close()
    return results

def basic_text_search(query, products, limit=10):
    """
    Fallback text search that uses keyword matching
    """
    query_norm = normalize_text(query)
    query_terms = query_norm.split()
    
    results = []
    for p in products:
        # Create a searchable text from all product fields
        searchable_text = normalize_text(
            f"{p.get('name', '')} {p.get('arabic_name', '')} "
            f"{p.get('brand', '')} {p.get('arabic_brand', '')} "
            f"{p.get('ingredients', '')} {p.get('arabic_ingredients', '')} "
            f"{p.get('notes', '')} {p.get('arabic_notes', '')} "
            f"{p.get('raw_text', '')}"
        )
        
        # Calculate a simple relevance score based on term frequency
        score = 0
        for term in query_terms:
            if term in searchable_text:
                score += searchable_text.count(term)
        
        if score > 0:  # Only include products with at least one match
            product = p.copy()
            product['relevance_score'] = score
            
            # Fetch images
            conn = get_conn()
            c = conn.cursor()
            c.execute("SELECT * FROM product_images WHERE product_id = ?", (product['id'],))
            product['images'] = [dict(row) for row in c.fetchall()]
            conn.close()
            
            results.append(product)
    
    # Sort by relevance score and limit results
    results.sort(key=lambda x: x['relevance_score'], reverse=True)
    return results[:limit]

def parse_smart_query(query):
    """
    Parses user query to extract Intent, Categories, and Ingredients
    using the normalized mappings and symptom detection.
    """
    query_norm = normalize_text(query)
    
    result = {
        'categories': [],
        'ingredients': [],
        'search_terms': []
    }
    
    # 1. Check Symptoms (Map symptom -> category)
    for symptom, category in SYMPTOM_MAPPINGS.items():
        if normalize_text(symptom) in query_norm:
            result['categories'].append(category)
    
    # 2. Check Explicit Categories
    for category, keywords in CATEGORY_KEYWORDS.items():
        for keyword in keywords:
            if normalize_text(keyword) in query_norm:
                result['categories'].append(category)
                break
                
    # 3. Check Ingredients
    for ingredient in INGREDIENT_KEYWORDS:
        if normalize_text(ingredient) in query_norm:
            result['ingredients'].append(ingredient)
            
    # 4. Remaining terms (remove stop words)
    # Using the tokenizer from before
    result['search_terms'] = tokenize_search_query(query)
    
    # Deduplicate categories
    result['categories'] = list(set(result['categories']))
    
    return result

def tokenize_search_query(query):
    """Tokenize and clean search query."""
    # Arabic stop words
    arabic_stop_words = {
        'في', 'من', 'إلى', 'على', 'عن', 'مع', 'هذا', 'هذه', 'ذلك',
        'التي', 'الذي', 'كان', 'يكون', 'أن', 'إن', 'ما', 'لا', 'انا',
        'عايز', 'حاجه', 'حاجة', 'شي', 'شيء', 'اريد', 'ابحث', 'لو', 'سمحت', 'عندك', 'فيه'
    }
    # English stop words
    english_stop_words = {
        'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for',
        'of', 'with', 'by', 'from', 'up', 'about', 'into', 'through', 'during',
        'i', 'want', 'need', 'something', 'show', 'find', 'search', 'me', 'give', 'do', 'you', 'have'
    }
    
    words = re.findall(r'[\w\u0600-\u06FF]+', query.lower())
    
    meaningful_words = [
        w for w in words 
        if len(w) > 1 and w not in arabic_stop_words and w not in english_stop_words
    ]
    
    return meaningful_words

# ============================================
# FLASK BLUEPRINT & DB SETUP
# ============================================

DetectorFactory.seed = 0
bp = Blueprint('product_scanner', __name__)
DB_PATH = os.path.join(os.path.dirname(__file__), "products.db")
IMAGE_DIR = "product_images"

def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30.0, isolation_level='DEFERRED')
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('PRAGMA busy_timeout=30000')
    return conn

def init_db():
    """Initialize database tables"""
    import shutil
    if os.path.exists(DB_PATH):
        try:
            # Simple backup
            shutil.copy2(DB_PATH, DB_PATH + ".bak")
        except: pass

    conn = get_conn()
    c = conn.cursor()
    
    # Products Table
    c.execute("""
    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sku TEXT,
        brand TEXT,
        arabic_brand TEXT,
        name TEXT,
        arabic_name TEXT,
        ingredients TEXT,
        arabic_ingredients TEXT,
        notes TEXT,
        arabic_notes TEXT,
        barcode TEXT,
        raw_text TEXT,
        arabic_raw_text TEXT,
        language TEXT,
        price NUMERIC DEFAULT 0.0,
        category_id INTEGER,
        created_at TEXT
    )""")
    
    # Categories Table
    c.execute("""
    CREATE TABLE IF NOT EXISTS product_categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name_en TEXT NOT NULL,
        name_ar TEXT NOT NULL,
        description TEXT,
        created_at TEXT
    )""")
    
    # Images Table
    c.execute("""
    CREATE TABLE IF NOT EXISTS product_images (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER NOT NULL,
        image_path TEXT NOT NULL,
        is_primary BOOLEAN DEFAULT 0,
        filename TEXT,
        FOREIGN KEY (product_id) REFERENCES products (id) ON DELETE CASCADE
    )""")
    
    # Full Text Search (FTS)
    c.execute("DROP TABLE IF EXISTS products_fts")
    c.execute("""
    CREATE VIRTUAL TABLE products_fts USING fts5(
        name, arabic_name, 
        brand, arabic_brand, 
        ingredients, arabic_ingredients, 
        notes, arabic_notes, 
        raw_text, arabic_raw_text, 
        content='products', content_rowid='id'
    )""")
    c.execute("INSERT INTO products_fts(products_fts) VALUES('rebuild')")
    
    # Seed default categories if empty
    c.execute("SELECT COUNT(*) FROM product_categories")
    if c.fetchone()[0] == 0:
        defaults = [
            ('Sunscreen', 'واقي شمس', 'Sun protection'),
            ('Acne Treatment', 'علاج حب الشباب', 'Acne care'),
            ('Moisturizer', 'مرطب', 'Hydration'),
            ('Anti-Aging', 'مضاد للشيخوخة', 'Anti-aging'),
            ('Hair Care', 'عناية بالشعر', 'Hair products'),
            ('Cleanser', 'غسول', 'Face wash'),
            ('Pain Relief', 'مسكن ألم', 'Pain management'),
            ('Brightening', 'تفتيح', 'Skin brightening')
        ]
        for en, ar, desc in defaults:
            c.execute("INSERT INTO product_categories (name_en, name_ar, description, created_at) VALUES (?,?,?,?)",
                      (en, ar, desc, datetime.utcnow().isoformat()))
            
    conn.commit()
    conn.close()

# ============================================
# API ENDPOINTS
# ============================================

@bp.route('/api/qa', methods=['POST'])
def qa_endpoint():
    """
    Intelligent QA endpoint that understands Arabic/English, 
    Categories, and Symptoms.
    """
    data = request.get_json() or {}
    question = data.get('question','').strip()
    
    if not question:
        return jsonify(success=False, message="Question required"), 400

    # 1. Parse Intent (Category/Symptom detection)
    parsed_intent = parse_smart_query(question)
    
    # 2. Perform Semantic Search (Vector based) or fallback to text search
    results = semantic_search_products(question, limit=10)
    
    # 3. Boost results that match specific parsed categories (Hybrid Search)
    if parsed_intent['categories']:
        conn = get_conn()
        c = conn.cursor()
        
        # Find IDs of categories detected
        cat_ids = []
        for cat_name in parsed_intent['categories']:
            c.execute("SELECT id FROM product_categories WHERE name_en LIKE ? OR name_ar LIKE ?", 
                      (f"%{cat_name}%", f"%{cat_name}%"))
            for r in c.fetchall():
                cat_ids.append(r[0])
                
        if cat_ids:
            # Fetch products in these categories
            placeholders = ','.join('?' * len(cat_ids))
            c.execute(f"SELECT p.*, c.name_en as cat_name_en, c.name_ar as cat_name_ar FROM products p LEFT JOIN product_categories c ON p.category_id = c.id WHERE p.category_id IN ({placeholders}) LIMIT 5", cat_ids)
            category_matches = [dict(r) for r in c.fetchall()]
            
            # Add to results if not already there (Boost them to top)
            existing_ids = {p['id'] for p in results}
            for p in category_matches:
                if p['id'] not in existing_ids:
                    p['relevance_score'] = 0.95 # Artificial boost
                    # Fetch images for these too
                    c.execute("SELECT * FROM product_images WHERE product_id = ?", (p['id'],))
                    p['images'] = [dict(row) for row in c.fetchall()]
                    results.insert(0, p) # Prepend
        
        conn.close()

    # 4. Format Response
    if results:
        try:
            lang = detect(question)
        except:
            lang = 'en'
        
        is_arabic = lang.startswith('ar')
        
        if is_arabic:
            answer_parts = [f"وجدنا {len(results)} منتجات مناسبة:\n"]
        else:
            answer_parts = [f"Found {len(results)} relevant products:\n"]
        
        for i, p in enumerate(results[:5], 1):
            score = p.get('relevance_score', 0)
            
            # Fetch Category Name if joined (semantic search does this)
            cat_name = p.get('cat_name_ar') if is_arabic else p.get('cat_name_en')
            if not cat_name: cat_name = "General"
            
            price = p.get('price', 0)
            
            if is_arabic:
                name = p.get('arabic_name') or p.get('name')
                brand = p.get('arabic_brand') or p.get('brand')
                answer_parts.append(f"\n{i}. {name}")
                answer_parts.append(f"   الماركة: {brand} | التصنيف: {cat_name}")
                # Add this line for ingredients
                ingredients = p.get('arabic_ingredients') or p.get('ingredients', '')
                if ingredients:
                    answer_parts.append(f"   المكونات: {ingredients[:200]}...")
                if price: answer_parts.append(f"   السعر: {price} ج.م")
                if p.get('arabic_notes'): answer_parts.append(f"   ملاحظة: {p.get('arabic_notes')[:200]}...")
            else:
                name = p.get('name')
                brand = p.get('brand')
                answer_parts.append(f"\n{i}. {name}")
                answer_parts.append(f"   Brand: {brand} | Category: {cat_name}")
                # Add this line for ingredients
                if p.get('ingredients'):
                    answer_parts.append(f"   Ingredients: {p.get('ingredients')[:200]}...")
                if price: answer_parts.append(f"   Price: {price} EGP")
                if p.get('notes'): answer_parts.append(f"   Note: {p.get('notes')[:200]}...")
        
        reply = "\n".join(answer_parts)
    else:
        reply = "No relevant products found. Try asking for a specific category like 'Sunscreen' or 'Acne'." if not parsed_intent['categories'] else "No products found in this category yet."
    
    return jsonify(success=True, answer=reply, products=results)

@bp.route('/api/get_categories', methods=['GET'])
def get_categories():
    try:
        conn = get_conn()
        c = conn.cursor()
        c.execute("SELECT * FROM product_categories ORDER BY name_en")
        categories = [dict(row) for row in c.fetchall()]
        conn.close()
        return jsonify(success=True, categories=categories)
    except Exception as e:
        return jsonify(success=False, message=str(e)), 500

@bp.route('/api/search_by_category', methods=['POST'])
def search_by_category():
    try:
        data = request.get_json() or {}
        category_id = data.get('category_id')
        conn = get_conn()
        c = conn.cursor()
        c.execute("SELECT * FROM products WHERE category_id = ? ORDER BY name", (category_id,))
        products = [dict(row) for row in c.fetchall()]
        
        for p in products:
            c.execute("SELECT * FROM product_images WHERE product_id = ?", (p['id'],))
            p['images'] = [dict(row) for row in c.fetchall()]
            
        conn.close()
        return jsonify(success=True, products=products)
    except Exception as e:
        return jsonify(success=False, message=str(e)), 500

@bp.route('/api/upload_product', methods=['POST'])
def upload_product():
    """OCR and Save Product"""
    try:
        ocr_only = request.form.get('ocr_only') == 'true'
        
        if 'file' in request.files:
            f = request.files['file']
            img_bytes = f.read()
        else:
            data = request.get_json(force=True)
            b64 = data.get('image_b64')
            if b64.startswith('data:'): b64 = b64.split(',',1)[1]
            img_bytes = base64.b64decode(b64)

        # OCR Logic
        image = Image.open(io.BytesIO(img_bytes))
        raw_text = pytesseract.image_to_string(image, lang='eng+ara')
        
        parsed = {
            "raw_text": raw_text,
            "name": "", "brand": "", "ingredients": "", "notes": "",
            "arabic_name": "", "arabic_brand": "", "arabic_ingredients": "", "arabic_notes": ""
        }
        
        # Simple heuristics for parsing
        lines = [l.strip() for l in raw_text.splitlines() if l.strip()]
        if lines:
            parsed['brand'] = lines[0]
            if len(lines) > 1: parsed['name'] = lines[1]
            
        # Detect Ingredients
        ing_match = re.search(r'(?i)(ingredients[:\s]*)(.+)', raw_text, flags=re.DOTALL)
        if ing_match:
            parsed['ingredients'] = ing_match.group(2)[:500]

        # Apply Overrides
        overrides = request.form.to_dict() if request.form else {}
        overrides.pop('ocr_only', None)
        parsed.update({k: v for k,v in overrides.items() if v})

        if not ocr_only:
            conn = get_conn()
            c = conn.cursor()
            c.execute("""
                INSERT INTO products (name, brand, arabic_name, arabic_brand, ingredients, 
                                     arabic_ingredients, notes, arabic_notes, raw_text, category_id, created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """, (
                parsed.get('name'), parsed.get('brand'), 
                parsed.get('arabic_name'), parsed.get('arabic_brand'),
                parsed.get('ingredients'), parsed.get('arabic_ingredients'),
                parsed.get('notes'), parsed.get('arabic_notes'),
                parsed.get('raw_text'), parsed.get('category_id'),
                datetime.utcnow().isoformat()
            ))
            rowid = c.lastrowid
            
            # Update FTS
            c.execute("INSERT INTO products_fts(rowid, name, brand, raw_text) VALUES (?,?,?,?)",
                      (rowid, parsed.get('name'), parsed.get('brand'), parsed.get('raw_text')))
            
            conn.commit()
            conn.close()
            parsed['id'] = rowid
        else:
            parsed['id'] = None

        return jsonify(success=True, product=parsed)

    except Exception as e:
        return jsonify(success=False, message=str(e)), 500

@bp.route('/api/get_product', methods=['POST'])
def get_product():
    data = request.get_json() or {}
    product_id = data.get('product_id')
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM products WHERE id = ?", (product_id,))
    p = c.fetchone()
    if not p:
        conn.close()
        return jsonify(success=False), 404
    
    prod = dict(p)
    c.execute("SELECT * FROM product_images WHERE product_id = ?", (product_id,))
    images = [dict(r) for r in c.fetchall()]
    conn.close()
    return jsonify(success=True, product=prod, images=images)

@bp.route('/api/add_product_image', methods=['POST'])
def add_product_image():
    try:
        product_id = request.form.get('product_id')
        file = request.files['file']
        
        if not os.path.exists(IMAGE_DIR): os.makedirs(IMAGE_DIR)
        
        filename = f"prod_{product_id}_{int(time.time())}.jpg"
        path = os.path.join(IMAGE_DIR, filename)
        file.save(path)
        
        conn = get_conn()
        conn.execute("INSERT INTO product_images (product_id, image_path) VALUES (?,?)", (product_id, path))
        conn.commit()
        conn.close()
        return jsonify(success=True)
    except Exception as e:
        return jsonify(success=False, message=str(e)), 500

@bp.route('/api/get_image/<int:image_id>', methods=['GET'])
def get_image(image_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT image_path FROM product_images WHERE id = ?", (image_id,))
    row = c.fetchone()
    conn.close()
    if row and os.path.exists(row[0]):
        return send_file(row[0], mimetype='image/jpeg')
    return jsonify(success=False), 404

@bp.route('/api/list_products', methods=['GET'])
def list_products():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id, name, brand, barcode, created_at FROM products ORDER BY created_at DESC LIMIT 200")
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return jsonify(success=True, products=rows)

@bp.route('/api/query_product', methods=['POST'])
def query_product():
    """Simple text search for the search bar (not the Q&A)"""
    data = request.get_json() or {}
    q = data.get('q','').strip()
    if not q:
        return jsonify(success=False, message="Query required"), 400
    
    # Reuse semantic search logic or basic SQL search
    # For now, let's keep it consistent with smart search
    results = semantic_search_products(q, limit=50)
    return jsonify(success=True, results=results)

@bp.route('/api/update_product', methods=['POST'])
def update_product():
    try:
        data = request.get_json() or {}
        product_id = data.get('product_id')
        if not product_id:
            return jsonify(success=False, message="Product ID required"), 400
            
        conn = get_conn()
        c = conn.cursor()
        
        # Build dynamic update query
        fields = ['name', 'brand', 'arabic_name', 'arabic_brand', 
                  'ingredients', 'arabic_ingredients', 'notes', 'arabic_notes', 
                  'barcode', 'sku', 'price', 'category_id']
        
        updates = []
        params = []
        for field in fields:
            if field in data:
                updates.append(f"{field} = ?")
                params.append(data[field])
                
        if not updates:
            return jsonify(success=True, message="No changes"), 200
            
        params.append(product_id)
        sql = f"UPDATE products SET {', '.join(updates)} WHERE id = ?"
        
        c.execute(sql, params)
        
        # Update FTS if text fields changed
        c.execute("""
            INSERT INTO products_fts(products_fts, rowid, name, brand, ingredients, notes) 
            VALUES('delete', ?, ?, ?, ?, ?)
        """, (product_id, data.get('name'), data.get('brand'), data.get('ingredients'), data.get('notes')))
        
        c.execute("""
            INSERT INTO products_fts(rowid, name, brand, ingredients, notes) 
            VALUES(?, ?, ?, ?, ?)
        """, (product_id, data.get('name'), data.get('brand'), data.get('ingredients'), data.get('notes')))
        
        conn.commit()
        conn.close()
        return jsonify(success=True)
    except Exception as e:
        return jsonify(success=False, message=str(e)), 500

@bp.route('/api/delete_product', methods=['POST'])
def delete_product():
    try:
        data = request.get_json() or {}
        product_id = data.get('product_id')
        conn = get_conn()
        c = conn.cursor()
        
        # Get images to delete files
        c.execute("SELECT image_path FROM product_images WHERE product_id = ?", (product_id,))
        images = c.fetchall()
        for img in images:
            if os.path.exists(img[0]):
                try: os.remove(img[0])
                except: pass
                
        c.execute("DELETE FROM products WHERE id = ?", (product_id,))
        c.execute("DELETE FROM products_fts WHERE rowid = ?", (product_id,))
        conn.commit()
        conn.close()
        return jsonify(success=True)
    except Exception as e:
        return jsonify(success=False, message=str(e)), 500

@bp.route('/api/delete_product_image', methods=['POST'])
def delete_product_image():
    try:
        data = request.get_json() or {}
        image_id = data.get('image_id')
        conn = get_conn()
        c = conn.cursor()
        c.execute("SELECT image_path FROM product_images WHERE id = ?", (image_id,))
        row = c.fetchone()
        if row and os.path.exists(row[0]):
            try: os.remove(row[0])
            except: pass
            
        c.execute("DELETE FROM product_images WHERE id = ?", (image_id,))
        conn.commit()
        conn.close()
        return jsonify(success=True)
    except Exception as e:
        return jsonify(success=False, message=str(e)), 500

# ============================================
# CATEGORY MANAGEMENT ENDPOINTS
# ============================================

@bp.route('/api/add_category', methods=['POST'])
def add_category():
    try:
        data = request.get_json() or {}
        name_en = data.get('name_en', '').strip()
        name_ar = data.get('name_ar', '').strip()
        description = data.get('description', '').strip()
        
        if not name_en or not name_ar:
            return jsonify(success=False, message="English and Arabic names are required"), 400
        
        conn = get_conn()
        c = conn.cursor()
        c.execute("""
            INSERT INTO product_categories (name_en, name_ar, description)
            VALUES (?, ?, ?)
        """, (name_en, name_ar, description))
        conn.commit()
        conn.close()
        
        return jsonify(success=True, message="Category added successfully")
    except Exception as e:
        return jsonify(success=False, message=str(e)), 500

@bp.route('/api/update_category', methods=['POST'])
def update_category():
    try:
        data = request.get_json() or {}
        category_id = data.get('category_id')
        name_en = data.get('name_en', '').strip()
        name_ar = data.get('name_ar', '').strip()
        description = data.get('description', '').strip()
        
        if not category_id or not name_en or not name_ar:
            return jsonify(success=False, message="Missing required fields"), 400
        
        conn = get_conn()
        c = conn.cursor()
        c.execute("""
            UPDATE product_categories 
            SET name_en = ?, name_ar = ?, description = ?
            WHERE id = ?
        """, (name_en, name_ar, description, category_id))
        conn.commit()
        conn.close()
        
        return jsonify(success=True, message="Category updated successfully")
    except Exception as e:
        return jsonify(success=False, message=str(e)), 500

@bp.route('/api/delete_category', methods=['POST'])
def delete_category():
    try:
        data = request.get_json() or {}
        category_id = data.get('category_id')
        
        if not category_id:
            return jsonify(success=False, message="Category ID is required"), 400
        
        conn = get_conn()
        c = conn.cursor()
        
        # Check if category is in use
        c.execute("SELECT COUNT(*) FROM products WHERE category_id = ?", (category_id,))
        count = c.fetchone()[0]
        
        if count > 0:
            conn.close()
            return jsonify(success=False, message=f"Cannot delete category with {count} products"), 400
        
        c.execute("DELETE FROM product_categories WHERE id = ?", (category_id,))
        conn.commit()
        conn.close()
        
        return jsonify(success=True, message="Category deleted successfully")
    except Exception as e:
        return jsonify(success=False, message=str(e)), 500