from flask import Flask, render_template, request, redirect, url_for, session, flash
import json
import os
from functools import wraps
from bson.objectid import ObjectId
from pymongo import MongoClient
from datetime import datetime, timedelta, time
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import pandas as pd
from io import BytesIO
from flask import send_file


app = Flask(__name__)
app.secret_key = 'mot_chuoi_bi_mat_bat_ky' # Cần thiết để dùng session
client = MongoClient('mongodb://localhost:27017/')
db = client['data']
DATA_FILE = 'data.json'
users_collection = db['users']
products_collection = db['products']
orders_collection = db['orders']
schedules_collection = db['schedules']
logs_collection = db['logs']
materials_collection = db['materials']
payslips_collection = db['payslips']
# # --- HÀM HỖ TRỢ ĐỌC/GHI JSON ---
# def load_data():
#     if not os.path.exists(DATA_FILE):
#         return {"users": [], "products": [], "schedules": [], "invoices": []}
#     with open(DATA_FILE, 'r', encoding='utf-8') as f:
#         return json.load(f)

# def save_data(data):
#     with open(DATA_FILE, 'w', encoding='utf-8') as f:
#         json.dump(data, f, ensure_ascii=False, indent=4)

# --- DECORATOR PHÂN QUYỀN ---
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def role_required(role):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if session.get('role') != role:
                return "Bạn không có quyền truy cập trang này!", 403
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# --- ROUTER CHÍNH ---

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
            phone = request.form['phone']
            password = request.form['password']
            
            # Tìm user trong MongoDB
            user = users_collection.find_one({"phone": phone, "password": password})
            
            if user:
                session['user_id'] = str(user['_id']) # _id của Mongo là Object, phải ép về chuỗi
                session['name'] = user['name']
                session['role'] = user['role']
                session['phone'] = user['phone']
                if session['role'] == 'customer':
                    return redirect(url_for('menu'))
                else:
                    return redirect(url_for('index'))
            else:
                flash('Sai số điện thoại hoặc mật khẩu!')
                
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        phone = request.form['phone']
        password = request.form['password']
        
        existing_user = users_collection.find_one({"phone": phone})
        
        if existing_user:
            flash('Số điện thoại đã được đăng ký!')
            return redirect(url_for('register'))
            
        # Thêm user mới vào collection users của MongoDB
        users_collection.insert_one({
            "name": name,
            "phone": phone,
            "password": password,
            "role": "customer"
        })
        
        flash('Đăng ký thành công! Vui lòng đăng nhập.')
        return redirect(url_for('login'))
        
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.route('/menu')
@login_required
def menu():
    products = list(products_collection.find())
    return render_template('menu.html', products=products)

# --- MODULE QUẢN LÝ NGƯỜI DÙNG ---
@app.route('/manage/users', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def manage_users():
    # Lấy toàn bộ user từ DB, sắp xếp theo tên
    users = list(users_collection.find().sort("name", 1))
    return render_template('manage_users.html', users=users)

# --- CHỨC NĂNG THÊM NGƯỜI DÙNG ---
@app.route('/manage/users/add', methods=['POST'])
@login_required
@role_required('admin')
def add_user():
    name = request.form.get('name')
    phone = request.form.get('phone')
    role = request.form.get('role')
    # Lấy mật khẩu từ form, nếu không nhập thì mặc định là '123'
    password = request.form.get('password') or '123'

    if users_collection.find_one({"phone": phone}):
        flash("Số điện thoại này đã được sử dụng!")
    else:
        users_collection.insert_one({
            "name": name,
            "phone": phone,
            "role": role,
            "password": password
        })
        flash(f"Đã thêm tài khoản cho {name} thành công!")
    
    return redirect(url_for('manage_users'))

# --- CHỨC NĂNG SỬA NGƯỜI DÙNG ---
@app.route('/manage/users/edit/<id>', methods=['POST'])
@login_required
@role_required('admin')
def edit_user(id):
    name = request.form.get('name')
    phone = request.form.get('phone')
    role = request.form.get('role')
    new_password = request.form.get('password') # Lấy mật khẩu mới từ form
    
    # Chuẩn bị dữ liệu cập nhật cơ bản
    update_data = {
        "name": name,
        "phone": phone,
        "role": role
    }
    
    # CHỈ cập nhật mật khẩu nếu người dùng có nhập vào ô mật khẩu mới
    if new_password and new_password.strip() != "":
        update_data["password"] = new_password

    users_collection.update_one(
        {"_id": ObjectId(id)},
        {"$set": update_data}
    )
    salary_per_shift = int(request.form.get('salary_per_shift', 150000))
    users_collection.update_one(
    {"_id": ObjectId(id)},
    {"$set": {
        "name": name,
        "phone": phone,
        "role": role,
        "salary_per_shift": salary_per_shift # Lưu vào DB
    }}
    )
    flash("Cập nhật thông tin thành công!")
    return redirect(url_for('manage_users'))

# --- CHỨC NĂNG XÓA NGƯỜI DÙNG ---
@app.route('/manage/users/delete/<id>')
@login_required
@role_required('admin')
def delete_user(id):
    # Không cho phép admin tự xóa chính mình (dựa trên session)
    if id == session.get('user_id'):
        flash("Bạn không thể tự xóa tài khoản của chính mình!")
    else:
        users_collection.delete_one({"_id": ObjectId(id)})
        flash("Đã xóa người dùng!")
    
    return redirect(url_for('manage_users'))

# --- TRANG DANH SÁCH SẢN PHẨM (ADMIN) ---
@app.route('/manage/products')
@login_required
@role_required('admin')
def manage_products():
    # Lấy toàn bộ sản phẩm từ DB
    products = list(products_collection.find())
    return render_template('manage_products.html', products=products)

# --- THÊM SẢN PHẨM MỚI ---
@app.route('/manage/products/add', methods=['POST'])
@login_required
@role_required('admin')
def add_product():
    name = request.form.get('name')
    price = int(request.form.get('price')) # Chuyển về số nguyên
    image = request.form.get('image')
    
    products_collection.insert_one({
        "name": name,
        "price": price,
        "image": image
    })
    flash(f"Đã thêm sản phẩm {name}!")
    return redirect(url_for('manage_products'))

# --- CẬP NHẬT SẢN PHẨM ---
@app.route('/manage/products/edit/<id>', methods=['POST'])
@login_required
@role_required('admin')
def edit_product(id):
    name = request.form.get('name')
    price = int(request.form.get('price'))
    image = request.form.get('image')
    
    products_collection.update_one(
        {"_id": ObjectId(id)},
        {"$set": {
            "name": name,
            "price": price,
            "image": image
        }}
    )
    flash("Đã cập nhật thông tin sản phẩm!")
    return redirect(url_for('manage_products'))

# --- XÓA SẢN PHẨM ---
@app.route('/manage/products/delete/<id>')
@login_required
@role_required('admin')
def delete_product(id):
    products_collection.delete_one({"_id": ObjectId(id)})
    flash("Đã xóa sản phẩm thành công!")
    return redirect(url_for('manage_products'))

# --- TRANG QUẢN LÝ LỊCH LÀM VIỆC ---
@app.route('/manage/schedules')
@login_required
@role_required('admin')
def manage_schedules():
    # 1. Xử lý độ lệch tuần (offset). Mặc định 0 là tuần hiện tại
    offset = request.args.get('offset', 0, type=int)
    today = datetime.today()
    
    # 2. Tìm ngày Thứ Hai của tuần được chọn
    monday = today - timedelta(days=today.weekday()) + timedelta(weeks=offset)
    
    # 3. Tạo danh sách 7 ngày của tuần đó
    dates = [(monday + timedelta(days=i)).strftime('%Y-%m-%d') for i in range(7)]
    shifts = ['Sáng (08:00 - 12:00)', 'Chiều (12:00 - 17:00)', 'Tối (17:00 - 22:00)']

    staffs = list(users_collection.find({"role": {"$in": ["staff", "admin"]}}))
    schedules_data = list(schedules_collection.find({"date": {"$in": dates}}))
    
    schedule_dict = {d: {s: [] for s in shifts} for d in dates}
    for sch in schedules_data:
        if sch['date'] in schedule_dict and sch['shift'] in schedule_dict[sch['date']]:
            schedule_dict[sch['date']][sch['shift']].append(sch)

    # 4. Lấy lịch sử cập nhật (Lấy 50 hành động mới nhất)
    logs = list(logs_collection.find().sort("timestamp", -1).limit(50))

    return render_template('manage_schedules.html', 
                           dates=dates, shifts=shifts, staffs=staffs, 
                           schedule_dict=schedule_dict, offset=offset, logs=logs)

# --- THÊM LỊCH LÀM ---
@app.route('/manage/schedules/add', methods=['POST'])
@login_required
def add_schedule():
    date = request.form.get('date')
    shift = request.form.get('shift')
    staff_id = request.form.get('staff_id')
    staff = users_collection.find_one({"_id": ObjectId(staff_id)})
    
    if staff:
        schedules_collection.insert_one({
            "date": date,
            "shift": shift,
            "staff_id": str(staff_id),
            "staff_name": staff['name']
        })
        
        # Ghi Log
        logs_collection.insert_one({
            "timestamp": datetime.now(),
            "action": f"Đã xếp ca {shift} ngày {date} cho {staff['name']}",
            "actor": session.get('name')
        })
        flash(f"Đã xếp lịch cho {staff['name']}!")
        
    return redirect(request.referrer or url_for('manage_schedules'))

# --- XÓA LỊCH LÀM ---
@app.route('/manage/schedules/delete/<id>')
@login_required
def delete_schedule(id):
    sch = schedules_collection.find_one({"_id": ObjectId(id)})
    if sch:
        schedules_collection.delete_one({"_id": ObjectId(id)})
        # Ghi Log
        logs_collection.insert_one({
            "timestamp": datetime.now(),
            "action": f"Đã hủy ca {sch['shift']} ngày {sch['date']} của {sch['staff_name']}",
            "actor": session.get('name')
        })
        flash("Đã hủy ca làm việc!")
    return redirect(request.referrer or url_for('manage_schedules'))

# --- TRANG XEM LỊCH (Dành cho Nhân viên) ---
@app.route('/my-schedule')
@login_required
@role_required('staff')
def my_schedule():
    user_id = session.get('user_id')
    # Lấy các ca làm việc của chính nhân viên đang đăng nhập
    my_shifts = list(schedules_collection.find({"staff_id": user_id}))
    return render_template('view_schedule.html', shifts=my_shifts)

# --- NHÂN VIÊN GỬI YÊU CẦU XIN NGHỈ ---
@app.route('/schedule/request-leave/<id>', methods=['POST'])
@login_required
def request_leave(id):
    reason = request.form.get('reason')
    sch = schedules_collection.find_one({"_id": ObjectId(id)})
    if sch:
        schedules_collection.update_one(
            {"_id": ObjectId(id)},
            {"$set": {"status": "pending_leave", "reason": reason}}
        )
        # Ghi Log
        logs_collection.insert_one({
            "timestamp": datetime.now(),
            "action": f"Xin nghỉ ca {sch['shift']} ngày {sch['date']}. Lý do: {reason}",
            "actor": session.get('name') # Tên nhân viên đang xin nghỉ
        })
    flash("Đã gửi yêu cầu xin nghỉ, vui lòng chờ duyệt!")
    return redirect(url_for('my_schedule'))

# --- ADMIN TỪ CHỐI XIN NGHỈ ---
@app.route('/manage/schedules/reject-leave/<id>')
@login_required
@role_required('admin')
def reject_leave(id):
    sch = schedules_collection.find_one({"_id": ObjectId(id)})
    
    if sch and sch.get('status') == 'pending_leave':
        # Dùng $unset của MongoDB để xóa 2 trường status và reason, đưa ca làm về bình thường
        schedules_collection.update_one(
            {"_id": ObjectId(id)},
            {"$unset": {"status": "", "reason": ""}}
        )
        
        # Ghi Log
        logs_collection.insert_one({
            "timestamp": datetime.now(),
            "action": f"Từ chối yêu cầu nghỉ ca {sch['shift']} ngày {sch['date']} của {sch['staff_name']}",
            "actor": session.get('name')
        })
        flash(f"Đã từ chối yêu cầu xin nghỉ của {sch['staff_name']}!")
        
    return redirect(request.referrer or url_for('manage_schedules'))

# --- ADMIN DUYỆT NGHỈ (Thêm vào route delete hoặc route riêng) ---
@app.route('/manage/schedules/approve-leave/<id>')
@login_required
@role_required('admin')
def approve_leave(id):
    # Admin đồng ý cho nghỉ => Xóa ca làm đó khỏi lịch
    schedules_collection.delete_one({"_id": ObjectId(id)})
    flash("Đã duyệt yêu cầu nghỉ và cập nhật lại lịch!")
    return redirect(url_for('manage_schedules'))


# --- GIỎ HÀNG & ĐẶT ĐỒ UỐNG ---
@app.route('/add_to_cart/<product_id>', methods=['POST'])
@login_required
def add_to_cart(product_id):
    # Khởi tạo giỏ hàng trong session nếu chưa có
    if 'cart' not in session:
        session['cart'] = {}
    
    cart = session['cart']
    quantity = int(request.form.get('quantity', 1)) # Lấy số lượng từ form, mặc định là 1
    
    # Nếu sản phẩm đã có trong giỏ, cộng dồn số lượng. Nếu chưa thì thêm mới.
    if product_id in cart:
        cart[product_id] += quantity
    else:
        cart[product_id] = quantity
        
    session.modified = True 
    flash("🛒 Đã thêm sản phẩm vào giỏ hàng!")
    return redirect(url_for('menu'))

@app.route('/cart')
@login_required
def view_cart():
    cart = session.get('cart', {})
    cart_items = []
    total_amount = 0
    
    # Duyệt qua các ID trong giỏ hàng và lấy thông tin chi tiết từ Database
    for p_id, qty in cart.items():
        product = products_collection.find_one({"_id": ObjectId(p_id)})
        if product:
            subtotal = product['price'] * qty
            total_amount += subtotal
            cart_items.append({
                "product_id": p_id,
                "name": product['name'],
                "price": product['price'],
                "quantity": qty,
                "subtotal": subtotal,
                "image": product.get('image', '')
            })
            
    return render_template('cart.html', cart_items=cart_items, total_amount=total_amount)

@app.route('/remove_from_cart/<product_id>')
@login_required
def remove_from_cart(product_id):
    cart = session.get('cart', {})
    if product_id in cart:
        cart.pop(product_id) # Xóa sản phẩm khỏi dictionary
        session['cart'] = cart
        session.modified = True
        flash("Đã xóa đồ uống khỏi giỏ hàng.")
    return redirect(url_for('view_cart'))

# --- API TÌM KIẾM KHÁCH HÀNG (AJAX) ---
@app.route('/api/search_customers')
@login_required
def search_customers():
    q = request.args.get('q', '').strip()
    if not q:
        return jsonify([])

    # Tìm kiếm gần đúng (regex) theo tên hoặc số điện thoại, không phân biệt hoa thường ('i')
    query = {
        "role": "customer",
        "$or": [
            {"name": {"$regex": q, "$options": "i"}},
            {"phone": {"$regex": q, "$options": "i"}}
        ]
    }
    
    # Lấy tối đa 10 kết quả
    customers = list(users_collection.find(query).limit(10))
    
    # Trả về mảng JSON chỉ chứa tên và sđt
    result = [{"name": c["name"], "phone": c["phone"]} for c in customers]
    return jsonify(result)

# --- ROUTE XÁC NHẬN ĐẶT HÀNG ---
@app.route('/place_order', methods=['POST'])
@login_required
def place_order():
    table_number = request.form.get('table_number')
    customer_phone = request.form.get('customer_phone')
    note = request.form.get('note')
    address = request.form.get('address') # <-- THÊM DÒNG NÀY ĐỂ NHẬN ĐỊA CHỈ
    
    cart = session.get('cart', {})
    if not cart:
        flash("Giỏ hàng của bạn đang trống!")
        return redirect(url_for('menu'))
        
    order_items = []
    total_amount = 0
    
    for p_id, qty in cart.items():
        product = products_collection.find_one({"_id": ObjectId(p_id)})
        if product:
            item_total = product['price'] * qty
            total_amount += item_total
            order_items.append({
                "product_id": p_id,
                "name": product['name'],
                "price": product['price'],
                "quantity": qty,
                "subtotal": item_total
            })

    if order_items:
        orders_collection.insert_one({
            "table_number": table_number,
            "customer_phone": customer_phone,
            "address": address, # <-- THÊM TRƯỜNG NÀY VÀO LÚC LƯU DB
            "note": note,
            "items": order_items,
            "total_amount": total_amount,
            "status": "pending",
            "created_at": datetime.now(),
            "customer_name": session.get('name')
        })
        
        session.pop('cart', None)
        flash(f"🎉 Đặt hàng thành công! Tổng tiền: {total_amount:,.0f}đ")
    
    if session.get('role') == 'customer':
        return redirect(url_for('menu'))
    return redirect(url_for('index'))


@app.route('/')
@login_required
@role_required('admin')
def index():
    # 1. XỬ LÝ THỜI GIAN
    # Lấy ngày được chọn từ bộ lọc (mặc định là hôm nay)
    date_str = request.args.get('date', datetime.now().strftime('%Y-%m-%d'))
    filter_date = datetime.strptime(date_str, '%Y-%m-%d')
    
    # Xác định mốc bắt đầu và kết thúc của ngày được chọn
    start_of_day = datetime.combine(filter_date, time.min)
    end_of_day = datetime.combine(filter_date, time.max)
    
    # Xác định mốc bắt đầu của tháng hiện tại
    now = datetime.now()
    start_of_month = datetime(now.year, now.month, 1)

    # 2. TÍNH DOANH THU THÁNG (Từ ngày 1 đến hiện tại)
    monthly_orders = list(orders_collection.find({
        "created_at": {"$gte": start_of_month},
        "status": "completed"
    }))
    monthly_revenue = sum(order.get('total_amount', 0) for order in monthly_orders)

    # 3. TRUY VẤN ĐƠN HÀNG TRONG NGÀY ĐƯỢC CHỌN
    today_orders = list(orders_collection.find({
        "created_at": {"$gte": start_of_day, "$lte": end_of_day}
    }).sort("created_at", -1))

    # 4. TÍNH DOANH THU NGÀY & DỮ LIỆU BIỂU ĐỒ TRÒN (Món bán chạy)
    total_revenue_today = 0
    product_sales = {} # Dictionary lưu: { "Tên món": Số lượng }

    for order in today_orders:
        if order.get('status') == 'completed':
            total_revenue_today += order.get('total_amount', 0)
            
            # Đếm số lượng từng món để vẽ biểu đồ tròn
            for item in order.get('items', []):
                name = item['name']
                qty = item['quantity']
                product_sales[name] = product_sales.get(name, 0) + qty

    # 5. DỮ LIỆU BIỂU ĐỒ CỘT (Doanh thu 7 ngày gần nhất)
    chart_labels = []
    chart_data = []
    for i in range(6, -1, -1):
        day = now - timedelta(days=i)
        d_start = datetime.combine(day, time.min)
        d_end = datetime.combine(day, time.max)
        
        # Tính tổng doanh thu của từng ngày trong 7 ngày
        day_revenue = 0
        day_orders = orders_collection.find({
            "created_at": {"$gte": d_start, "$lte": d_end},
            "status": "completed"
        })
        for o in day_orders:
            day_revenue += o.get('total_amount', 0)
            
        chart_labels.append(day.strftime('%d/%m')) # Nhãn trục X 
        chart_data.append(day_revenue)             # Giá trị trục Y

    # 6. GỬI DỮ LIỆU SANG GIAO DIỆN
    return render_template('index.html', 
                           orders=today_orders, 
                           total_orders=len(today_orders), 
                           total_revenue=total_revenue_today,
                           monthly_revenue=monthly_revenue,
                           selected_date=date_str,
                           chart_labels=chart_labels,
                           chart_data=chart_data,
                           pie_labels=list(product_sales.keys()),
                           pie_values=list(product_sales.values()),
                           now=now)

# --- Route Hủy Đơn Hàng ---
@app.route('/cancel_order/<id>')
@login_required
def cancel_order(id):
    orders_collection.update_one(
        {"_id": ObjectId(id)},
        {"$set": {"status": "cancelled"}}
    )
    flash("Đã hủy đơn hàng!")
    return redirect(url_for('index'))

# --- ROUTE XỬ LÝ HOÀN THÀNH ĐƠN HÀNG ---
@app.route('/complete_order/<id>')
@login_required
def complete_order(id):
    orders_collection.update_one(
        {"_id": ObjectId(id)},
        {"$set": {"status": "completed"}}
    )
    flash("Đã hoàn thành đơn hàng!")
    return redirect(url_for('index'))

# --- route xóa sạch giỏ hàng ---
@app.route('/clear_cart')
@login_required
def clear_cart():
    session.pop('cart', None)
    flash("Đã xóa toàn bộ giỏ hàng.")
    return redirect(url_for('view_cart'))


# ======================
# ---  QUẢN LÝ KHO  ---
# ======================

@app.route('/manage/inventory')
@login_required
@role_required('admin')
def manage_inventory():
    materials = list(materials_collection.find())
    # Chỉ lấy các log thuộc danh mục 'kho', sắp xếp mới nhất lên đầu
    logs = list(logs_collection.find({"category": "inventory"}).sort("timestamp", -1).limit(50))
    return render_template('manage_inventory.html', materials=materials, logs=logs)

@app.route('/manage/inventory/add', methods=['POST'])
@login_required
@role_required('admin')
def add_material():
    name = request.form.get('name')
    unit = request.form.get('unit')
    
    # Thêm nguyên liệu mới với tồn kho mặc định là 0
    materials_collection.insert_one({
        "name": name,
        "unit": unit,
        "stock": 0
    })
    flash(f"Đã thêm nguyên liệu mới: {name}")
    return redirect(url_for('manage_inventory'))

@app.route('/manage/inventory/update/<id>', methods=['POST'])
@login_required
@role_required('admin')
def update_inventory(id):
    action = request.form.get('action') 
    # Ép kiểu sang số thực (float) để linh hoạt, nhưng giao diện sẽ chỉ cho phép nhập số nguyên
    qty = float(request.form.get('qty', 0))
    reason = request.form.get('reason', '')
    
    material = materials_collection.find_one({"_id": ObjectId(id)})
    if not material:
        return redirect(url_for('manage_inventory'))
        
    current_stock = material.get('stock', 0)
    
    if action == 'import':
        new_stock = current_stock + qty
        # '%g' giúp loại bỏ phần thập phân .0 nếu là số tròn
        log_msg = f"➕ Nhập kho: {'%g' % qty} {material['unit']} {material['name']} (Nguồn: {reason})"
    else:
        # BÁO LỖI NẾU XUẤT VƯỢT QUÁ TỒN KHO
        if qty > current_stock:
            flash(f"Lỗi: Tồn kho chỉ còn {'%g' % current_stock} {material['unit']}. Không đủ để xuất!", "error")
            return redirect(url_for('manage_inventory'))
            
        new_stock = current_stock - qty
        # Không ghi lý do vào log nếu là thao tác xuất kho
        log_msg = f"➖ Xuất kho: {'%g' % qty} {material['unit']} {material['name']}"
        
    # Cập nhật số lượng mới vào Database
    materials_collection.update_one(
        {"_id": ObjectId(id)},
        {"$set": {"stock": new_stock}}
    )
    
    # Ghi lại lịch sử (Log)
    logs_collection.insert_one({
        "timestamp": datetime.now(),
        "category": "inventory", 
        "action": log_msg,
        "actor": session.get('name')
    })
    
    flash("Đã cập nhật số lượng kho thành công!", "success")
    return redirect(url_for('manage_inventory'))

# --- 1. TRANG QUẢN LÝ LƯƠNG NÂNG CAO ---
@app.route('/manage/salary', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def manage_salary():
    now = datetime.now()
    month_str = request.args.get('month', now.strftime('%Y-%m'))
    year, month = map(int, month_str.split('-'))

    staffs = list(users_collection.find({"role": {"$in": ["staff", "admin"]}}))
    salary_data = []

    for staff in staffs:
        # Lấy mức lương riêng của từng người (mặc định 150k nếu chưa cài đặt)
        rate = staff.get('salary_per_shift', 150000)
        
        # Đếm số ca làm
        shift_count = schedules_collection.count_documents({
            "staff_id": str(staff['_id']),
            "date": {"$regex": f"^{month_str}"}
        })
        
        # Lấy thông tin Thưởng/Phạt/Trạng thái từ collection payslips
        payslip = payslips_collection.find_one({
            "staff_id": str(staff['_id']),
            "month": month_str
        }) or {}

        bonus = payslip.get('bonus', 0)
        penalty = payslip.get('penalty', 0)
        status = payslip.get('status', 'unpaid') # 'paid' hoặc 'unpaid'
        
        total_salary = (shift_count * rate) + bonus - penalty

        salary_data.append({
            "staff_id": str(staff['_id']),
            "name": staff['name'],
            "rate": rate,
            "shift_count": shift_count,
            "bonus": bonus,
            "penalty": penalty,
            "total": total_salary,
            "status": status
        })

    return render_template('manage_salary.html', 
                           salary_data=salary_data, 
                           selected_month=month_str)

# --- 2. CẬP NHẬT THƯỞNG/PHẠT/TRẠNG THÁI ---
@app.route('/manage/salary/update', methods=['POST'])
@login_required
@role_required('admin')
def update_payslip():
    staff_id = request.form.get('staff_id')
    month = request.form.get('month')
    bonus = int(request.form.get('bonus', 0))
    penalty = int(request.form.get('penalty', 0))
    status = request.form.get('status')

    payslips_collection.update_one(
        {"staff_id": staff_id, "month": month},
        {"$set": {
            "bonus": bonus,
            "penalty": penalty,
            "status": status,
            "updated_at": datetime.now()
        }},
        upsert=True # Nếu chưa có bản ghi tháng này thì tạo mới
    )
    flash("Đã cập nhật bảng lương!")
    return redirect(url_for('manage_salary', month=month))

# --- 3. XUẤT BÁO CÁO EXCEL ---
@app.route('/manage/salary/export/<month>')
@login_required
@role_required('admin')
def export_salary_excel(month):
    # Tái cấu trúc logic lấy dữ liệu giống manage_salary
    staffs = list(users_collection.find({"role": {"$in": ["staff", "admin"]}}))
    export_list = []

    for staff in staffs:
        rate = staff.get('salary_per_shift', 150000)
        shift_count = schedules_collection.count_documents({
            "staff_id": str(staff['_id']), "date": {"$regex": f"^{month}"}
        })
        payslip = payslips_collection.find_one({"staff_id": str(staff['_id']), "month": month}) or {}
        
        bonus = payslip.get('bonus', 0)
        penalty = payslip.get('penalty', 0)
        total = (shift_count * rate) + bonus - penalty
        
        export_list.append({
            "Nhân viên": staff['name'],
            "Số ca": shift_count,
            "Lương/Ca": rate,
            "Thưởng": bonus,
            "Phạt": penalty,
            "Tổng nhận": total,
            "Trạng thái": "Đã thanh toán" if payslip.get('status') == 'paid' else "Chưa trả"
        })

    df = pd.DataFrame(export_list)
    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='BangLuong')
    output.seek(0)

    return send_file(output, 
                     download_name=f"Bang_Luong_{month}.xlsx", 
                     as_attachment=True)


if __name__ == '__main__':
    app.run(debug=True)