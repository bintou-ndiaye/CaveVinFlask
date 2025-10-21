import os
import uuid
# AJOUT DE current_app
from flask import Flask, render_template, request, redirect, url_for, session, flash, current_app 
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

# --- Configuration des Téléversements (CONSOLIDÉE ET NETTOYÉE) ---
UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'} 

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
# 20MB max pour les fichiers (optionnel mais recommandé)
app.config['MAX_CONTENT_LENGTH'] = 20 * 1024 * 1024 

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# Vérifie et crée les dossiers nécessaires au démarrage
with app.app_context():
    # Crée le dossier d'instance (souvent géré par Flask, mais sécurisé ici)
    instance_path = os.path.join(current_app.root_path, 'instance')
    os.makedirs(instance_path, exist_ok=True)
    
    # Crée le dossier d'upload
    upload_path = os.path.join(current_app.root_path, UPLOAD_FOLDER)
    os.makedirs(upload_path, exist_ok=True)

# --- Le reste de votre app.py (Modèles, routes, etc.) suit ici ---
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

# Dans app.py, modifiez la route delete_shelf
@app.route('/delete_shelf/<int:shelf_id>', methods=['POST'])
@login_required
def delete_shelf(shelf_id):
    user_id = session['user_id']
    shelf = Shelf.query.filter_by(id=shelf_id, user_id=user_id).first_or_404()
    
    # Vérifie si des bouteilles ACTIVES sont sur cette étagère
    active_bottles_on_shelf_count = Bottle.query.filter_by(
        shelf_id=shelf_id, 
        is_archived=False
    ).count()
    
    if active_bottles_on_shelf_count > 0:
        flash(f"Impossible de supprimer l'étagère '{shelf.name}'. Elle contient encore {active_bottles_on_shelf_count} bouteille(s) active(s). Déplacez-les ou archivez-les d'abord.", 'danger')
        return redirect(url_for('dashboard'))
        
    try:
        # Si la seule chose liée est l'historique (bouteilles archivées), la suppression est permise.
        db.session.delete(shelf)
        db.session.commit()
        flash(f"L'étagère '{shelf.name}' a été supprimée.", 'success')
    except Exception as e:
        db.session.rollback()
        flash("Une erreur s'est produite lors de la suppression de l'étagère.", 'danger')
        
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

            # --- DÉBUT DE LA GESTION D'IMAGE CORRIGÉE ---
            image_url = ''
            
            if 'image_file' in request.files:
                file = request.files['image_file']
                
                if file.filename != '' and allowed_file(file.filename):
                    # 1. Utilisation du UUID pour un nom de fichier unique et sécurisé
                    filename_base = secure_filename(os.path.basename(file.filename))
                    unique_filename = str(uuid.uuid4()) + '_' + filename_base
                    
                    # 2. Chemin de sauvegarde correct
                    save_path = os.path.join(current_app.root_path, app.config['UPLOAD_FOLDER'], unique_filename)
                    file.save(save_path)
                    
                    # 3. Définition de l'URL publique Flask (pour la base de données)
                    image_url = url_for('static', filename='uploads/' + unique_filename)
                
                # --- Ancien code laissé en place si la nouvelle méthode échoue (ne devrait pas arriver) ---
                elif file.filename != '' and allowed_file(file.filename):
                    # Vôtre ancienne méthode
                    filename_old = secure_filename(f"{user_id}_{os.path.basename(file.filename)}")
                    save_path_old = os.path.join(app.config['UPLOAD_FOLDER'], filename_old)
                    # NOTE : Le path peut ne pas être absolu ici, ce qui peut causer des problèmes dans certains environnements
                    file.save(save_path_old) 
                    image_url = url_for('static', filename=f'uploads/{filename_old}')
                # --- FIN de l'ancien code ---

            # Si aucune nouvelle image, utilise l'image existante si en mode duplication
            if not image_url and source_bottle and source_bottle.image_url:
                image_url = source_bottle.image_url
            # Sinon, utilise l'image par défaut (placeholder)
            elif not image_url:
                image_url = f"https://placehold.co/100x150/9333EA/ffffff?text={name.split()[0]}"
            
            # --- FIN DE LA GESTION D'IMAGE CORRIGÉE ---
            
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
                image_url=image_url, user_id=user_id, # <-- image_url est définie ici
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
# Dans app.py, modifiez la route remove_bottle

@app.route('/remove_bottle/<int:bottle_id>', methods=['GET', 'POST'])
@login_required
def remove_bottle(bottle_id):
    user_id = session['user_id']
    bottle_repr = Bottle.query.filter_by(id=bottle_id, user_id=user_id).first_or_404()

    # --- 1. Calculer la quantité totale du lot (GET et POST) ---
    # Détermine la quantité totale actuelle de ce vin (Domaine/Nom/Millésime) sur cette étagère
    lot_quantity = db.session.query(func.sum(Bottle.quantity)).filter(
        Bottle.user_id == user_id,
        Bottle.is_archived == False,
        Bottle.domain == bottle_repr.domain,
        Bottle.name == bottle_repr.name,
        Bottle.vintage == bottle_repr.vintage,
        Bottle.shelf_id == bottle_repr.shelf_id
    ).scalar() or 0

    if lot_quantity == 0:
        # Empêche l'accès au formulaire si le lot est déjà vide (ne devrait pas arriver si le dashboard est correct)
        flash("Ce lot de bouteilles n'a plus de stock actif.", "warning")
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        # --- 2. GESTION DU POST (Archivage / Suppression) ---
        
        # Récupération des données du formulaire
        quantity_to_remove = int(request.form.get('quantity', 1))
        action = request.form.get('action')
        rating = request.form.get('rating')
        comment = request.form.get('comment')
        
        # Validation de la quantité
        if quantity_to_remove <= 0 or quantity_to_remove > lot_quantity:
            flash(f"La quantité à retirer ({quantity_to_remove}) doit être entre 1 et {lot_quantity}.", 'danger')
            return redirect(url_for('remove_bottle', bottle_id=bottle_id))

        try:
            # Récupérer les bouteilles qui composent ce lot (une par une)
            bottles_in_lot = Bottle.query.filter_by(
                user_id=user_id,
                is_archived=False,
                domain=bottle_repr.domain,
                name=bottle_repr.name,
                vintage=bottle_repr.vintage,
                shelf_id=bottle_repr.shelf_id
            ).order_by(Bottle.id).all()
            
            bottles_removed_count = 0
            
            # Traiter l'archivage/suppression bouteille par bouteille
            for bottle in bottles_in_lot:
                if bottles_removed_count >= quantity_to_remove:
                    break
                
                # Nombre de bouteilles à retirer de cette entrée de BD
                qty_to_process = min(bottle.quantity, quantity_to_remove - bottles_removed_count)

                if action == 'archive':
                    # Si on archive: Créer une entrée d'archive et réduire l'inventaire actif
                    
                    # Crée une entrée archivée
                    new_archived_bottle = Bottle(
                        user_id=user_id,
                        domain=bottle.domain,
                        name=bottle.name,
                        wine_type=bottle.wine_type,
                        vintage=bottle.vintage,
                        region=bottle.region,
                        shelf_id=bottle.shelf_id,
                        price=bottle.price,
                        image_url=bottle.image_url,
                        quantity=qty_to_process,
                        is_archived=True, # MARQUÉ COMME ARCHIVÉ
                        personal_rating=int(rating) if rating else None,
                        personal_comment=comment
                    )
                    db.session.add(new_archived_bottle)

                elif action == 'delete':
                    # Si on supprime, on ne fait rien avec les données (elles disparaissent)
                    pass
                
                # Mettre à jour la bouteille active (inventaire)
                bottle.quantity -= qty_to_process
                bottles_removed_count += qty_to_process

                # Si la quantité active atteint zéro, marquer l'entrée comme supprimée
                # Note: On garde l'entrée 'bottle_repr' active même si sa quantité est 0. 
                # Le dashboard gère l'affichage par la somme des quantités.
            
            # Supprimer les entrées d'inventaire dont la quantité atteint zéro
            Bottle.query.filter_by(user_id=user_id, 
                                   is_archived=False, 
                                   domain=bottle_repr.domain, 
                                   name=bottle_repr.name, 
                                   vintage=bottle_repr.vintage, 
                                   shelf_id=bottle_repr.shelf_id, 
                                   quantity=0).delete(synchronize_session='fetch')


            db.session.commit()
            
            if action == 'archive':
                flash(f"{quantity_to_remove} bouteille(s) archivée(s) avec succès (disponible dans l'Archive).", 'success')
            else:
                flash(f"{quantity_to_remove} bouteille(s) supprimée(s) définitivement.", 'success')

            return redirect(url_for('dashboard'))

        except Exception as e:
            db.session.rollback()
            flash(f"Une erreur s'est produite lors du retrait : {e}", 'danger')
            return redirect(url_for('remove_bottle', bottle_id=bottle_id))

    # --- 3. GESTION DU GET (Affichage du formulaire) ---
    # Passer la quantité totale du lot au template
    return render_template('remove_bottle.html', 
                           bottle=bottle_repr, 
                           lot_quantity=lot_quantity)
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

# Dans app.py, ajoutez les imports nécessaires en haut du fichier si non présents
from sqlalchemy import func
from werkzeug.utils import secure_filename
import os
import uuid # Pour générer des noms de fichiers uniques

# ... (votre code existant) ...

@app.route('/unarchive_lot', methods=['POST'])
@login_required
def unarchive_lot():
    """Remet un lot complet de bouteilles de l'archive dans l'inventaire actif."""
    user_id = session['user_id']
    # Les données sont envoyées via un formulaire POST caché
    domain = request.form.get('domain')
    name = request.form.get('name')
    vintage = request.form.get('vintage', type=int)

    if not all([domain, name, vintage]):
        flash("Informations de lot incomplètes pour la restauration.", 'danger')
        return redirect(url_for('archive'))

    try:
        # Met à jour TOUTES les bouteilles archivées correspondant au lot
        Bottle.query.filter_by(
            user_id=user_id,
            domain=domain,
            name=name,
            vintage=vintage,
            is_archived=True
        ).update({Bottle.is_archived: False}, synchronize_session='fetch')
        
        db.session.commit()
        flash(f"Le lot '{domain} {name} {vintage}' a été restauré dans votre inventaire actif.", 'success')
    except Exception as e:
        db.session.rollback()
        flash(f"Erreur lors de la restauration du lot : {e}", 'danger')

    return redirect(url_for('archive'))


@app.route('/delete_archived_lot', methods=['POST'])
@login_required
def delete_archived_lot():
    """Supprime définitivement un lot complet de bouteilles de l'archive."""
    user_id = session['user_id']
    # Les données sont envoyées via un formulaire POST caché
    domain = request.form.get('domain')
    name = request.form.get('name')
    vintage = request.form.get('vintage', type=int)
    total_quantity = request.form.get('total_quantity') # Utilisé uniquement pour le message de confirmation

    if not all([domain, name, vintage]):
        flash("Informations de lot incomplètes pour la suppression définitive.", 'danger')
        return redirect(url_for('archive'))

    try:
        # Supprime DÉFINITIVEMENT TOUTES les bouteilles archivées correspondant au lot
        deleted_count = Bottle.query.filter_by(
            user_id=user_id,
            domain=domain,
            name=name,
            vintage=vintage,
            is_archived=True
        ).delete(synchronize_session='fetch')
        
        db.session.commit()
        flash(f"{deleted_count} bouteille(s) du lot '{domain} {name} {vintage}' ont été SUPPRIMÉES DÉFINITIVEMENT de l'archive.", 'success')
    except Exception as e:
        db.session.rollback()
        flash(f"Erreur lors de la suppression définitive du lot : {e}", 'danger')

    return redirect(url_for('archive'))



# N'oubliez pas d'ajouter l'importation de func au début de app.py si ce n'est pas déjà fait:
# from sqlalchemy import func

if __name__ == '__main__':
    with app.app_context():
        db.create_all() 
    app.run(debug=True)