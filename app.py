import os
from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from werkzeug.utils import secure_filename 
from sqlalchemy import func

# --- Configuration de base ---
app = Flask(__name__)
app.config['SECRET_KEY'] = 'votre_super_cle_secrete'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///cave_temp.db'  
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False 
db = SQLAlchemy(app)

# --- Configuration des Téléversements ---
UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

if not os.path.exists(os.path.join(app.root_path, 'instance')):
    os.makedirs(os.path.join(app.root_path, 'instance'))
if not os.path.exists(os.path.join(app.root_path, UPLOAD_FOLDER)):
    os.makedirs(os.path.join(app.root_path, UPLOAD_FOLDER))

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# --- Modèles de la Base de Données ---
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    username = db.Column(db.String(80), unique=True, nullable=False)
    cave_name = db.Column(db.String(100), nullable=True)

    bottles = db.relationship('Bottle', backref='owner', lazy=True)
    shelves = db.relationship('Shelf', backref='owner', lazy=True)

class Shelf(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    max_capacity = db.Column(db.Integer, default=50)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    bottles = db.relationship('Bottle', backref='location', lazy=True, cascade="all, delete-orphan")

class Bottle(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    domain = db.Column(db.String(100), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    wine_type = db.Column(db.String(50), nullable=False)
    vintage = db.Column(db.Integer)
    region = db.Column(db.String(100))
    shelf_id = db.Column(db.Integer, db.ForeignKey('shelf.id'), nullable=False)
    quantity = db.Column(db.Integer, default=1)
    price = db.Column(db.Float)
    image_url = db.Column(db.String(255))
    is_archived = db.Column(db.Boolean, default=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    personal_rating = db.Column(db.Integer)
    personal_comment = db.Column(db.Text)

# --- Fonctions utilitaires ---
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash("Veuillez vous connecter pour accéder à cette page.", "danger")
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# --- Routes d'Authentification ---
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form['email'].lower()
        password = request.form['password']
        confirm_password = request.form['confirm_password']
        username = request.form['username']
        cave_name = request.form.get('cave_name')

        if password != confirm_password:
            flash("Les mots de passe ne correspondent pas.", "danger")
            return redirect(url_for('register')) 

        if User.query.filter_by(email=email).first():
            flash("Cet email est déjà utilisé.", "danger")
            return redirect(url_for('register')) 
            
        if User.query.filter_by(username=username).first():
            flash("Ce pseudo est déjà utilisé. Veuillez en choisir un autre.", "danger")
            return redirect(url_for('register')) 

        hashed_pw = generate_password_hash(password)
        
        new_user = User(
            email=email, 
            password_hash=hashed_pw, 
            username=username,
            cave_name=cave_name
        )
        db.session.add(new_user)
        db.session.commit()

        flash("Inscription réussie ! Vous pouvez maintenant vous connecter.", "success")
        return redirect(url_for('login')) 
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].lower()
        password = request.form['password']

        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password_hash, password): 
            session['user_id'] = user.id
            session['email'] = user.email
            flash("Connexion réussie !", "success")
            return redirect(url_for('dashboard')) 
        else:
            flash("Email ou mot de passe incorrect.", "danger")
            return render_template('login.html')

    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    flash("Vous êtes déconnecté(e).", "info")
    return redirect(url_for('login'))

@app.route('/')
def index():
    return redirect(url_for('dashboard'))

# --- Route Tableau de Bord (Dashboard) ---
# Dans app.py, modifiez la fonction dashboard
# Dans app.py, remplacez la fonction dashboard
@app.route('/dashboard')
@login_required
def dashboard():
    user_id = session['user_id']
    user = User.query.get(user_id)
    
    if user is None:
        session.pop('user_id', None) 
        flash("Votre session a expiré ou vos données utilisateur sont introuvables. Veuillez vous reconnecter.", "warning")
        return redirect(url_for('login')) 
    
    shelves = Shelf.query.filter_by(user_id=user_id).all()

    # --- 1. Récupérer les bouteilles groupées pour l'inventaire ---
    # Nous groupons PAR étagère car l'inventaire est affiché par emplacement.
    grouped_bottles = db.session.query(
        Bottle.domain,
        Bottle.name,
        Bottle.wine_type,
        Bottle.vintage,
        Bottle.region,
        Bottle.shelf_id,
        func.sum(Bottle.quantity).label('total_quantity'), 
        func.min(Bottle.id).label('representative_id'), 
        func.min(Bottle.price).label('representative_price'), 
        func.min(Bottle.image_url).label('representative_image_url') 
    ).filter(
        Bottle.user_id == user_id,
        Bottle.is_archived == False
    ).group_by(
        Bottle.domain,
        Bottle.name,
        Bottle.wine_type,
        Bottle.vintage,
        Bottle.region,
        Bottle.shelf_id
    ).all()
    
    # --- 2. PRÉPARATION DES STATISTIQUES ET CALCULS DE SYNTHÈSE ---
    bottle_stats = {}
    total_bottles = 0
    total_value = 0
    
    # Dictionnaire temporaire pour s'assurer que les stats globales ne sont calculées qu'une fois
    calculated_stats_keys = set()
    
    for lot in grouped_bottles:
        
        # Le calcul de la SYNTHÈSE DOIT se faire pour CHAQUE lot de l'inventaire
        total_bottles += lot.total_quantity
        if lot.representative_price:
            total_value += lot.total_quantity * lot.representative_price

        # Clé pour les stats (Note/Commentaire - commun à toutes les étagères/utilisateurs)
        key = f"{lot.domain}-{lot.name}-{lot.vintage}"
        
        # Calculer les stats globales UNE SEULE FOIS par type de vin
        if key not in calculated_stats_keys:
            
            # Requête pour la note moyenne (TOUS les utilisateurs - C'EST LA CORRECTION DU PARTAGE)
            avg_rating = db.session.query(
                func.avg(Bottle.personal_rating)
            ).filter(
                Bottle.domain == lot.domain,
                Bottle.name == lot.name,
                Bottle.vintage == lot.vintage,
                Bottle.personal_rating.isnot(None)
            ).scalar()
            
            # Requête pour les commentaires (TOUS les utilisateurs - C'EST LA CORRECTION DU PARTAGE)
            comments = db.session.query(Bottle.personal_comment, User.username).join(User).filter(
                Bottle.domain == lot.domain,
                Bottle.name == lot.name,
                Bottle.vintage == lot.vintage,
                Bottle.personal_comment.isnot(None)
            ).all()
            
            bottle_stats[key] = {
                'avg_rating': round(avg_rating, 1) if avg_rating else None,
                'comments': comments
            }
            
            calculated_stats_keys.add(key)
        
    # Charger les étagères dans un dictionnaire pour un accès rapide dans le template
    shelf_map = {s.id: s.name for s in shelves}

    return render_template('dashboard.html', 
                           grouped_bottles=grouped_bottles, 
                           shelves=shelves, 
                           shelf_map=shelf_map, 
                           total_bottles=total_bottles, 
                           total_value=total_value, 
                           user=user, 
                           email=user.email,
                           bottle_stats=bottle_stats)
@app.route('/add_shelf', methods=['GET', 'POST'])
@login_required
def add_shelf():
    user_id = session['user_id']
    if request.method == 'POST':
        shelf_name = request.form['name']
        max_capacity = request.form.get('max_capacity', 50) 
        
        try:
            max_capacity = int(max_capacity)
        except ValueError:
            flash("La capacité maximale doit être un nombre.", "danger")
            return redirect(url_for('add_shelf'))
        
        new_shelf = Shelf(name=shelf_name, max_capacity=max_capacity, user_id=user_id)
        db.session.add(new_shelf)
        db.session.commit()
        flash(f"Étagère '{shelf_name}' créée avec une capacité de {max_capacity}.", "success")
        return redirect(url_for('dashboard'))
    return render_template('add_shelf.html')

@app.route('/delete_shelf/<int:shelf_id>', methods=['POST'])
@login_required
def delete_shelf(shelf_id):
    shelf = Shelf.query.filter_by(id=shelf_id, user_id=session['user_id']).first_or_404()
    
    if Bottle.query.filter_by(shelf_id=shelf_id, is_archived=False).count() > 0:
        flash("Impossible de supprimer l'étagère, elle contient encore des bouteilles.", "danger")
        return redirect(url_for('dashboard'))
    
    db.session.delete(shelf)
    db.session.commit()
    flash(f"L'étagère '{shelf.name}' a été supprimée.", "success")
    return redirect(url_for('dashboard'))

# --- Route AJOUTER BOUTEILLE (add_bottle) ---
@app.route('/add_bottle', defaults={'source_bottle_id': None}, methods=['GET', 'POST'])
@app.route('/add_bottle/<int:source_bottle_id>', methods=['GET', 'POST'])
@login_required
def add_bottle(source_bottle_id):
    user_id = session['user_id']
    shelves = Shelf.query.filter_by(user_id=user_id).order_by(Shelf.name).all()

    source_bottle = None
    if source_bottle_id:
        source_bottle = Bottle.query.filter_by(id=source_bottle_id, user_id=user_id).first_or_404()

    if not shelves and request.method == 'GET':
        flash("Vous devez d'abord créer une étagère avant d'ajouter une bouteille.", "warning")
        return redirect(url_for('add_shelf'))

    if request.method == 'POST':
        try:
            domain = request.form['domain']
            name = request.form['name']
            wine_type = request.form['wine_type']
            vintage = request.form['vintage']
            region = request.form['region']
            shelf_id = int(request.form['shelf_id'])
            quantity = int(request.form['quantity'])
            price = float(request.form['price'])
            personal_rating = request.form.get('personal_rating')
            personal_comment = request.form.get('personal_comment')

            image_url = '' 
            if 'image_file' in request.files:
                file = request.files['image_file']
                if file.filename != '' and allowed_file(file.filename):
                    filename = secure_filename(f"{user_id}_{os.path.basename(file.filename)}")
                    save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                    file.save(save_path)
                    image_url = url_for('static', filename=f'uploads/{filename}')
                
            if not image_url and source_bottle and source_bottle.image_url:
                image_url = source_bottle.image_url
            elif not image_url:
                image_url = f"https://placehold.co/100x150/9333EA/ffffff?text={name.split()[0]}"
            
            shelf = Shelf.query.get(shelf_id)
            if not shelf:
                flash("Étagère sélectionnée non valide.", "danger")
                return redirect(url_for('add_bottle'))
                
            current_bottles = sum(b.quantity for b in shelf.bottles if not b.is_archived)
            
            if current_bottles + quantity > shelf.max_capacity:
                available = shelf.max_capacity - current_bottles
                flash(f"Capacité dépassée ! L'étagère '{shelf.name}' ne peut accueillir que {max(0, available)} bouteille(s) de plus (Max : {shelf.max_capacity}).", "danger")
                return render_template('add_bottle.html', shelves=shelves, source_bottle=source_bottle)

            new_bottle = Bottle(
                domain=domain, name=name, wine_type=wine_type, vintage=vintage,
                region=region, shelf_id=shelf_id, quantity=quantity, price=price,
                image_url=image_url, user_id=user_id,
                personal_rating=int(personal_rating) if personal_rating else None,
                personal_comment=personal_comment,
                is_archived=False
            )
            db.session.add(new_bottle)
            db.session.commit()
            flash("Bouteille ajoutée avec succès !", "success")
            return redirect(url_for('dashboard'))
        except Exception as e:
            flash(f"Une erreur s'est produite lors de l'ajout : {e}", "danger")
            return render_template('add_bottle.html', shelves=shelves, source_bottle=source_bottle)

    return render_template('add_bottle.html', shelves=shelves, source_bottle=source_bottle)

@app.route('/remove_bottle/<int:bottle_id>', methods=['GET', 'POST'])
@login_required
def remove_bottle(bottle_id):
    bottle = Bottle.query.filter_by(id=bottle_id, user_id=session['user_id'], is_archived=False).first_or_404()
    
    if request.method == 'POST':
        quantity_to_remove = int(request.form.get('quantity', 1))
        action = request.form.get('action')
        rating = request.form.get('rating')
        comment = request.form.get('comment')

        if quantity_to_remove > bottle.quantity:
              flash("La quantité à retirer dépasse la quantité en cave.", "danger")
              return redirect(url_for('remove_bottle', bottle_id=bottle_id))
        
        if quantity_to_remove == bottle.quantity:
            if action == 'archive':
                bottle.is_archived = True
                bottle.personal_rating = int(rating) if rating else None
                bottle.personal_comment = comment
                bottle.quantity = 0 
                flash(f"{bottle.domain} {bottle.name} (Millésime {bottle.vintage}) archivé(e).", "success")
            elif action == 'delete':
                db.session.delete(bottle)
                flash(f"{bottle.domain} {bottle.name} (Millésime {bottle.vintage}) supprimé(e) définitivement.", "success")
        else:
            bottle.quantity -= quantity_to_remove
            flash(f"{quantity_to_remove} bouteille(s) de {bottle.name} retirée(s). {bottle.quantity} restante(s).", "success")

        db.session.commit()
        return redirect(url_for('dashboard'))

    return render_template('remove_bottle.html', bottle=bottle)
# Dans app.py, ajoutez cette nouvelle route après les autres routes existantes :

@app.route('/archive')
@login_required
def archive():
    user_id = session['user_id']
    user = User.query.get(user_id)
    
    # 1. Récupérer TOUTES les bouteilles archivées de l'utilisateur
    archived_bottles = Bottle.query.filter_by(user_id=user_id, is_archived=True).all()
    
    # 2. Préparer les données pour l'affichage (similaire au tableau de bord)
    # Nous regroupons par Domaine/Nom/Millésime pour un affichage propre
    grouped_archived_bottles = db.session.query(
        Bottle.domain,
        Bottle.name,
        Bottle.wine_type,
        Bottle.vintage,
        Bottle.region,
        func.sum(Bottle.quantity).label('total_quantity'), # Quantité Archivée
        func.max(Bottle.personal_rating).label('last_rating'), # Note la plus récente (ou max)
        func.min(Bottle.image_url).label('representative_image_url') 
    ).filter(
        Bottle.user_id == user_id,
        Bottle.is_archived == True
    ).group_by(
        Bottle.domain,
        Bottle.name,
        Bottle.wine_type,
        Bottle.vintage,
        Bottle.region
    ).all()
    
    # Calcul des stats communautaires (Note moyenne et commentaires)
    bottle_stats = {}
    for lot in grouped_archived_bottles:
        key = f"{lot.domain}-{lot.name}-{lot.vintage}"
        
        # Réutilise la logique de calcul de stats communautaires (sans filtre user_id)
        if key not in bottle_stats:
            avg_rating = db.session.query(
                func.avg(Bottle.personal_rating)
            ).filter(
                Bottle.domain == lot.domain,
                Bottle.name == lot.name,
                Bottle.vintage == lot.vintage,
                Bottle.personal_rating.isnot(None)
            ).scalar()
            
            comments = db.session.query(Bottle.personal_comment, User.username).join(User).filter(
                Bottle.domain == lot.domain,
                Bottle.name == lot.name,
                Bottle.vintage == lot.vintage,
                Bottle.personal_comment.isnot(None)
            ).all()
            
            bottle_stats[key] = {
                'avg_rating': round(avg_rating, 1) if avg_rating else None,
                'comments': comments
            }
            
    total_archived = sum(lot.total_quantity for lot in grouped_archived_bottles)
    
    return render_template('archive.html', 
                           grouped_archived_bottles=grouped_archived_bottles,
                           total_archived=total_archived,
                           bottle_stats=bottle_stats,
                           user=user)

# N'oubliez pas d'ajouter l'importation de func au début de app.py si ce n'est pas déjà fait:
# from sqlalchemy import func

if __name__ == '__main__':
    with app.app_context():
        db.create_all() 
    app.run(debug=True)