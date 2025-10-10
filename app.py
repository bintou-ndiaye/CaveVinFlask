import os
from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from werkzeug.utils import secure_filename # NOUVEL IMPORT

# --- Configuration de base ---
app = Flask(__name__)
app.config['SECRET_KEY'] = 'votre_super_cle_secrete'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///cave.db'
db = SQLAlchemy(app)

# --- Configuration des Téléversements ---
UPLOAD_FOLDER = 'static/uploads' # Dossier où les images seront stockées
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Assurez-vous que le dossier d'upload existe
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

# Fonction utilitaire pour vérifier l'extension
def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# --- Modèles de la Base de Données (Assurez-vous qu'ils correspondent à votre structure) ---
# Dans app.py, trouvez la classe User et ajoutez les champs :
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    
    # NOUVEAUX CHAMPS
    username = db.Column(db.String(80), unique=True, nullable=False) # Pseudo de l'utilisateur
    cave_name = db.Column(db.String(100), nullable=True) # Nom de la cave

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
    wine_type = db.Column(db.String(50), nullable=False) # Rouge, Blanc, Rosé, etc.
    vintage = db.Column(db.Integer)
    region = db.Column(db.String(100))
    shelf_id = db.Column(db.Integer, db.ForeignKey('shelf.id'), nullable=False)
    quantity = db.Column(db.Integer, default=1)
    price = db.Column(db.Float) # Prix d'achat unitaire
    image_url = db.Column(db.String(255))
    is_archived = db.Column(db.Boolean, default=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    # Données d'archivage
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

# --- Routes d'Authentification (à titre d'exemple) ---
# Dans app.py, trouvez la fonction register
# Dans app.py, modifiez la route /register
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form['email'].lower()
        password = request.form['password']
        confirm_password = request.form['confirm_password']
        
        # NOUVELLES DONNÉES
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
            username=username, # Ajout du pseudo
            cave_name=cave_name # Ajout du nom de la cave
        )
        db.session.add(new_user)
        db.session.commit()

        flash("Inscription réussie ! Vous pouvez maintenant vous connecter.", "success")
        return redirect(url_for('login')) 
    
    return render_template('register.html')

# Dans app.py, trouvez la fonction login
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].lower()
        password = request.form['password']

        user = User.query.filter_by(email=email).first()

        # Si l'utilisateur est trouvé ET que le mot de passe est correct
        if user and check_password_hash(user.password_hash, password): 
            session['user_id'] = user.id
            session['email'] = user.email
            flash("Connexion réussie !", "success")
            return redirect(url_for('dashboard')) # <--- RETURN 1 (Succès POST)
        else:
            flash("Email ou mot de passe incorrect.", "danger")
            # 🚨 POINT CLÉ: En cas d'échec de la connexion POST, vous devez retourner à la page !
            return render_template('login.html') # <--- RETURN 2 (Échec POST)

    # 🚨 POINT CLÉ: Ceci est le cas où la méthode est GET (Chargement initial de la page)
    return render_template('login.html') # <--- RETURN 3 (Méthode GET)
@app.route('/logout')
def logout():
    session.pop('user_id', None)
    flash("Vous êtes déconnecté(e).", "info")
    return redirect(url_for('login'))

@app.route('/')
def index():
    return redirect(url_for('dashboard'))

# --- Route Tableau de Bord (Dashboard) ---
# Dans app.py, trouvez la fonction dashboard

# Dans app.py, modifiez la fonction dashboard

# --- Route Tableau de Bord (Dashboard) ---
@app.route('/dashboard')
@login_required
def dashboard():
    user_id = session['user_id']
    
    user = User.query.get(user_id)
    
    # 1. Vérification de l'utilisateur
    if user is None:
        session.pop('user_id', None)
        flash("Votre session a expiré ou vos données utilisateur sont introuvables. Veuillez vous reconnecter.", "warning")
        return redirect(url_for('login')) 
    
    # 2. CHARGEMENT DES DONNÉES (CORRIGÉ)
    
    # Définition de 'bottles'
    bottles = Bottle.query.filter_by(user_id=user_id, is_archived=False).all()
    
    # 🚨 LIGNE AJOUTÉE/CORRIGÉE POUR DÉFINIR 'shelves' 🚨
    shelves = Shelf.query.filter_by(user_id=user_id).all()

    total_bottles = sum(b.quantity for b in bottles)
    total_value = sum(b.quantity * b.price for b in bottles if b.price)

    # 3. RENDU DU TEMPLATE (Utilise maintenant la variable 'shelves' définie)
    return render_template('dashboard.html', 
                           bottles=bottles, 
                           shelves=shelves, 
                           total_bottles=total_bottles, 
                           total_value=total_value, 
                           user=user, 
                           email=user.email)
@app.route('/add_shelf', methods=['GET', 'POST'])
@login_required
def add_shelf():
    user_id = session['user_id']
    if request.method == 'POST':
        shelf_name = request.form['name']
        max_capacity = request.form.get('max_capacity', 50) # Prend 50 si non spécifié
        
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

# --- Route Supprimer Étagère (delete_shelf) ---
# Dans app.py, modifiez la route /delete_shelf
@app.route('/delete_shelf/<int:shelf_id>', methods=['POST'])
@login_required
def delete_shelf(shelf_id):
    shelf = Shelf.query.filter_by(id=shelf_id, user_id=session['user_id']).first_or_404()
    
    # --- VÉRIFICATION DE L'ÉTAGÈRE VIDE ---
    # On cherche les bouteilles NON archivées
    if Bottle.query.filter_by(shelf_id=shelf_id, is_archived=False).count() > 0:
        flash("Impossible de supprimer l'étagère, elle contient encore des bouteilles.", "danger")
        return redirect(url_for('dashboard'))
    # --- FIN VÉRIFICATION ---
    
    # Suppression si vide
    db.session.delete(shelf)
    db.session.commit()
    flash(f"L'étagère '{shelf.name}' a été supprimée.", "success")
    return redirect(url_for('dashboard'))

# --- Route AJOUTER BOUTEILLE (add_bottle) ---
@app.route('/add_bottle', methods=['GET', 'POST'])
@login_required
def add_bottle():
    user_id = session['user_id']
    shelves = Shelf.query.filter_by(user_id=user_id).order_by(Shelf.name).all()

    if not shelves and request.method == 'GET':
        flash("Vous devez d'abord créer une étagère avant d'ajouter une bouteille.", "warning")
        return redirect(url_for('add_shelf'))

    if request.method == 'POST':
        try:
            # Récupération des données du formulaire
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

            # --- GESTION DU TÉLÉVERSEMENT DE FICHIER ---
            image_url = '' 
            if 'image_file' in request.files:
                file = request.files['image_file']
                
                if file.filename != '' and allowed_file(file.filename):
                    # Génère un nom de fichier sécurisé et unique (avec l'ID utilisateur)
                    filename = secure_filename(f"{user_id}_{os.path.basename(file.filename)}")
                    
                    save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                    file.save(save_path)
                    
                    # Chemin stocké dans la DB (relatif au dossier static)
                    image_url = url_for('static', filename=f'uploads/{filename}')
                
            # Si aucun fichier n'a été téléversé, utilise l'image par défaut
            if not image_url:
                 image_url = f"https://placehold.co/100x150/9333EA/ffffff?text={name.split()[0]}"
            # --- FIN GESTION TÉLÉVERSEMENT ---
            
            # --- VÉRIFICATION DE LA CAPACITÉ MAXIMALE AJOUTÉE ---
            shelf = Shelf.query.get(shelf_id)
            if not shelf:
                flash("Étagère sélectionnée non valide.", "danger")
                return redirect(url_for('add_bottle'))
                
            # Calcule la quantité actuelle sur l'étagère
            current_bottles = sum(b.quantity for b in shelf.bottles if not b.is_archived)
            
            # Vérifie si la nouvelle quantité dépasse la capacité
            if current_bottles + quantity > shelf.max_capacity:
                available = shelf.max_capacity - current_bottles
                # Le message affiche "0" si l'étagère est pleine
                flash(f"Capacité dépassée ! L'étagère '{shelf.name}' ne peut accueillir que {max(0, available)} bouteille(s) de plus (Max : {shelf.max_capacity}).", "danger")
                return render_template('add_bottle.html', shelves=shelves)
            # --- FIN VÉRIFICATION CAPACITÉ ---

            # Création de l'objet Bottle
            new_bottle = Bottle(
                domain=domain, name=name, wine_type=wine_type, vintage=vintage,
                region=region, shelf_id=shelf_id, quantity=quantity, price=price,
                image_url=image_url, user_id=user_id,
                personal_rating=int(personal_rating) if personal_rating else None,
                personal_comment=personal_comment
            )
            db.session.add(new_bottle)
            db.session.commit()
            flash("Bouteille ajoutée avec succès !", "success")
            return redirect(url_for('dashboard'))
        except Exception as e:
            flash(f"Une erreur s'est produite lors de l'ajout : {e}", "danger")
            return render_template('add_bottle.html', shelves=shelves)

    return render_template('add_bottle.html', shelves=shelves)


# --- Route Retirer Bouteille (remove_bottle) (corrigée) ---
@app.route('/remove_bottle/<int:bottle_id>', methods=['GET', 'POST'])
@login_required
def remove_bottle(bottle_id):
    bottle = Bottle.query.filter_by(id=bottle_id, user_id=session['user_id'], is_archived=False).first_or_404()
    
    if request.method == 'POST':
        # ... (Logique de retrait, archivage ou suppression) ...
        quantity_to_remove = int(request.form.get('quantity', 1))
        action = request.form.get('action')
        rating = request.form.get('rating')
        comment = request.form.get('comment')

        if quantity_to_remove > bottle.quantity:
             flash("La quantité à retirer dépasse la quantité en cave.", "danger")
             return redirect(url_for('remove_bottle', bottle_id=bottle_id))
        
        if quantity_to_remove == bottle.quantity:
            # Soit on l'archive/consomme, soit on le supprime
            if action == 'archive':
                bottle.is_archived = True
                bottle.personal_rating = int(rating) if rating else None
                bottle.personal_comment = comment
                bottle.quantity = 0 # La quantité restante est 0
                flash(f"{bottle.domain} {bottle.name} (Millésime {bottle.vintage}) archivé(e).", "success")
            elif action == 'delete':
                db.session.delete(bottle)
                flash(f"{bottle.domain} {bottle.name} (Millésime {bottle.vintage}) supprimé(e) définitivement.", "success")
        else:
            # Réduire la quantité
            bottle.quantity -= quantity_to_remove
            flash(f"{quantity_to_remove} bouteille(s) de {bottle.name} retirée(s). {bottle.quantity} restante(s).", "success")

        db.session.commit()
        return redirect(url_for('dashboard'))

    return render_template('remove_bottle.html', bottle=bottle)


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)