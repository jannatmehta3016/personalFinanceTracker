from flask import Flask, render_template, request, redirect, url_for, session, flash,abort,Response
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func, extract
import csv
import io

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///finance.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False 
app.secret_key = 'abcdefghi'           

db = SQLAlchemy(app)
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    email = db.Column(db.String(150), nullable=False, unique=True)
    password = db.Column(db.String(150), nullable=False)

class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    transactions = db.relationship('Transaction',  back_populates='category', lazy=True)

class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    amount = db.Column(db.Float, nullable=False)
    date = db.Column(db.Date, nullable=False)
    description = db.Column(db.Text)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    category = db.relationship("Category", back_populates="transactions")

@app.route('/transactions/import', methods=['GET', 'POST'])
def import_transactions():
    errors = []
    if request.method == 'POST':
        file = request.files.get('file')
        if not file or not file.filename.endswith('.csv'):
            errors.append("Please upload a valid CSV file.")
        else:
            # Read and process CSV
            content = file.stream.read().decode('utf-8')
            reader = csv.DictReader(content.splitlines())
            for idx, row in enumerate(reader, start=2):  # start=2 to match line numbers (header is line 1)
                try:
                    amount = float(row.get('amount', ''))
                    date_val = row.get('date')
                    category_name = row.get('category')
                    description = row.get('description', '')

                    # Category lookup (by name)
                    category = Category.query.filter_by(name=category_name).first()
                    if not category:
                        errors.append(f"Line {idx}: Category '{category_name}' not found.")
                        continue

                    # Date validation
                    try:
                        date_obj = datetime.strptime(date_val, '%Y-%m-%d')
                    except Exception:
                        errors.append(f"Line {idx}: Invalid date '{date_val}'. Use YYYY-MM-DD format.")
                        continue

                    # Create transaction
                    new_trans = Transaction(
                        user_id=session['user_id'],
                        amount=amount,
                        date=date_obj,
                        category_id=category.id,
                        description=description
                    )
                    db.session.add(new_trans)
                except Exception as e:
                    errors.append(f"Line {idx}: {str(e)}")
            if not errors:
                db.session.commit()
                flash('Transactions imported successfully!')
                return redirect(url_for('transactions'))
            else:
                db.session.rollback()
    return render_template('import_transactions.html', errors=errors)
@app.route('/export-csv')
def export_csv():
    if 'user_id' not in session:
        flash('Please log in to export.')
        return redirect(url_for('login'))

    user_id = session['user_id']
    transactions = Transaction.query.filter_by(user_id=user_id).order_by(Transaction.date.desc()).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Date', 'Amount', 'Category', 'Description'])

    for txn in transactions:
        writer.writerow([txn.date.strftime('%Y-%m-%d'), txn.amount, txn.category.name, txn.description])

    output.seek(0)

    return Response(output, mimetype='text/csv',
                    headers={"Content-Disposition": "attachment;filename=transactions.csv"})
@app.route('/')
def home():
    return render_template("landingPage.html")
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')

        if not username or not email or not password or not confirm_password:
            flash('Please fill in all required fields.', 'danger')
            return redirect(url_for('register'))

        if password != confirm_password:
            flash('Passwords do not match.', 'danger')
            return redirect(url_for('register'))

        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            flash('User with this email already exists.', 'danger')
            return redirect(url_for('register'))

        new_user = User(username=username, email=email,
                        password=generate_password_hash(password))
        db.session.add(new_user)
        db.session.commit()

        flash('Registration successful! Please log in.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')  # Use 'email' to match form
        password = request.form.get('password')

        user = User.query.filter_by(email=email).first()

        if not user or not check_password_hash(user.password, password):
            flash('Invalid login credentials', 'danger')
            return redirect(url_for('login'))

        session['user_id'] = user.id
        flash('Login successful!', 'success')
        return redirect(url_for('dashboard'))

    return render_template('login.html')

@app.route('/delete_transaction/<int:id>', methods=['POST'])
def delete_transaction(id):
    if 'user_id' not in session:
        flash('Please login to delete transactions.', 'danger')
        return redirect(url_for('login'))

    transaction = Transaction.query.get(id)
    if transaction:
        db.session.delete(transaction)
        db.session.commit()
        flash('Transaction deleted.', 'success')
    else:
        flash('Transaction not found.', 'danger')

    return redirect(url_for('transactions'))

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))
@app.route('/profile', methods=['GET', 'POST'])
def profile():
    if 'user_id' not in session:
        flash('Please log in to access your profile.', 'danger')
        return redirect(url_for('login'))

    user = User.query.get(session['user_id'])

    if request.method == 'POST':
        new_email = request.form.get('email')
        if new_email and new_email != user.email:
            user.email = new_email
            db.session.commit()
            flash('Email updated successfully!', 'success')
        else:
            flash('No changes made.', 'info')
        # Refetch user so template shows updated data
        user = User.query.get(session['user_id'])

    return render_template('profile.html', user=user)

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        flash('Please log in to access the dashboard.')
        return redirect(url_for('login'))

    uid = session['user_id']
    user = User.query.get(uid)

    # Existing total_income, total_expenses, balance code here...
    income_cat = Category.query.filter_by(name='Salary').first()
    total_income = (
        db.session.query(func.sum(Transaction.amount))
        .filter(Transaction.user_id == uid,
                Transaction.category_id == income_cat.id if income_cat else True)
        .scalar() or 0.0
    )
    total_expenses = (
        db.session.query(func.sum(Transaction.amount))
        .filter(Transaction.user_id == uid,
                Transaction.category_id != income_cat.id if income_cat else True)
        .scalar() or 0.0
    )
    balance = total_income - total_expenses
    # Category-wise totals
    cat_rows = (
        db.session.query(Category.name, func.sum(Transaction.amount))
        .join(Transaction, Transaction.category_id == Category.id)
        .filter(Transaction.user_id == uid)
        .group_by(Category.name)
        .all()
    )
    cat_labels = [row[0] for row in cat_rows]
    cat_values = [float(row[1] or 0) for row in cat_rows]

    # Monthly totals for current year
    year = datetime.utcnow().year
    month_rows = (
        db.session.query(extract('month', Transaction.date), func.sum(Transaction.amount))
        .filter(Transaction.user_id == uid, extract('year', Transaction.date) == year)
        .group_by(extract('month', Transaction.date))
        .order_by(extract('month', Transaction.date))
        .all()
    )
    month_labels = [int(row[0]) for row in month_rows]
    month_values = [float(row[1] or 0) for row in month_rows]

    return render_template('dashboard.html',
                           user=user,
                           total_income=total_income,
                           total_expenses=total_expenses,
                           balance=balance,
                           cat_labels=cat_labels,
                           cat_values=cat_values,
                           month_labels=month_labels,
                           month_values=month_values,
                           sel_year=year)
@app.route('/edit_transaction/<int:id>', methods=['GET', 'POST'])
def edit_transaction(id):
    if 'user_id' not in session:
        flash('Please login to edit transactions.', 'danger')
        return redirect(url_for('login'))

    transaction = Transaction.query.get_or_404(id)

    if request.method == 'POST':
        amount = request.form.get('amount')
        category_id = request.form.get('category_id')
        description = request.form.get('description')
        date = request.form.get('date')
        transaction.date = datetime.strptime(date, '%Y-%m-%d').date()

        if not amount or not category_id or not description or not date:
            flash('All fields are required.', 'danger')
            return redirect(url_for('edit_transaction', id=id))

        transaction.amount = amount
        transaction.category_id = category_id
        transaction.description = description
        transaction.date = datetime.strptime(date, '%Y-%m-%d').date()
        db.session.commit()

        flash('Transaction updated successfully!', 'success')
        return redirect(url_for('transactions'))

    categories = Category.query.all()
    return render_template('edit_transaction.html', transaction=transaction, categories=categories)

from datetime import datetime
from flask import request, session, flash, redirect, url_for, render_template

@app.route('/add_transaction', methods=['GET', 'POST'])
def add_transaction():
    if 'user_id' not in session:
        flash('Please login to add transactions.', 'danger')
        return redirect(url_for('login'))

    if request.method == 'POST':
        try:
            amount = float(request.form.get('amount'))
            description = request.form.get('description')
            category_id = int(request.form.get('category_id'))
            date_str = request.form.get('date')  # e.g. '2025-10-24'

            # Convert string to date object
            date = datetime.strptime(date_str, '%Y-%m-%d').date()

            # Create Transaction object
            transaction = Transaction(
                amount=amount,
                date=date,
                description=description,
                category_id=category_id,
                user_id=session['user_id']
            )
            db.session.add(transaction)
            db.session.commit()
            flash('Transaction added successfully!', 'success')
            return redirect(url_for('transactions'))

        except ValueError:
            flash('Invalid input. Please check your data.', 'danger')
            return redirect(url_for('add_transaction'))

    # On GET request, load categories for the form
    categories = Category.query.all()
    return render_template('add_transaction.html', categories=categories)

# View and add categories
@app.route('/categories', methods=['GET', 'POST'])
def categories():
    if 'user_id' not in session:
        flash('Please log in to manage categories.')
        return redirect(url_for('login'))
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        if name and not Category.query.filter_by(name=name).first():
            new_cat = Category(name=name)
            db.session.add(new_cat)
            db.session.commit()
    cats = Category.query.all()
    return render_template('categories.html', categories=cats)

# Delete a category
@app.route('/categories/delete/<int:cat_id>', methods=['POST','GET'])
def delete_category(cat_id):
    cat = Category.query.get_or_404(cat_id)
    linked_transactions = Transaction.query.filter_by(category_id=cat_id).first()
    if linked_transactions:
        flash('Cannot delete category with transactions. Please delete or reassign those transactions first.')
        return redirect(url_for('categories'))
    db.session.delete(cat)
    db.session.commit()
    return redirect(url_for('categories'))


# Transactions route with filters and pagination
@app.route('/transactions', methods=['GET', 'POST'])
def transactions():
    if 'user_id' not in session:
        flash('Please log in to view transactions.')
        return redirect(url_for('login'))

    user_id = session['user_id']
    categories = Category.query.all()

    # Pagination and filters from request args
    page = request.args.get('page', 1, type=int)
    year = request.args.get('year', type=int)
    month = request.args.get('month', type=int)
    category_id = request.args.get('category', type=int)
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    min_amount = request.args.get('min_amount', type=float)
    max_amount = request.args.get('max_amount', type=float)


    # Base query filtered by user_id
    query = Transaction.query.filter_by(user_id=user_id)

    # Year/month filters
    if year:
        query = query.filter(extract('year', Transaction.date) == year)
    if month:
        query = query.filter(extract('month', Transaction.date) == month)
    if min_amount is not None:
         query = query.filter(Transaction.amount >= min_amount)
    if max_amount is not None:
        query = query.filter(Transaction.amount <= max_amount)   

    # Category filter
    if category_id:
        query = query.filter(Transaction.category_id == category_id)

    # Date range filter (assuming Transaction.date is a datetime/date field)
    if start_date:
        query = query.filter(Transaction.date >= start_date)
    if end_date:
        query = query.filter(Transaction.date <= end_date)

    # Pagination
    pagination = query.order_by(Transaction.date.desc()).paginate(page=page, per_page=10, error_out=False)

    return render_template('transactions.html',
                           transactions=pagination.items,
                           pagination=pagination,
                           categories=categories,
                           selected_year=year,
                           selected_month=month,
                           selected_category=category_id,
                           start_date=start_date,
                           end_date=end_date)
def create_default_categories():
    categories = ['Food', 'Rent', 'Salary', 'Education']
    for c in categories:
        if not Category.query.filter_by(name=c).first():
            new_cat = Category(name=c)
            db.session.add(new_cat)
    db.session.commit()

if __name__ == '__main__':
    with app.app_context():
        db.create_all()  # Create tables
        create_default_categories()  # Populate default data
    app.run(debug=True)


