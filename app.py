import os
from datetime import datetime
from flask import Flask, render_template, redirect, url_for, request, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from sqlalchemy.orm import relationship
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash, check_password_hash

# --- Configuration de l'Application ---
app = Flask(__name__)
# Utiliser un chemin relatif pour la BDD (SQLite) et une clé secrète
app.config['SECRET_KEY'] = 'ma_super_cle_secrete_et_unique_2025'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///cave.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'info'
login_manager.login_message = 'Veuillez vous connecter pour accéder à cette page.'

@login_manager.user_loader
def load_user(user_id):
    """Charge l'utilisateur pour Flask-Login."""
    return User.query.get(int(user_id))

# --- Modèles de Base de Données (DB) ---

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    # Relation 1-à-1 avec Cave (Chaque utilisateur a UNE cave)
    cave = relationship("Cave", back_populates="user", uselist=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Cave(db.Model):
    __tablename__ = 'caves'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    # Clé étrangère vers l'utilisateur (IMPORTANT pour l'isolation)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), unique=True, nullable=False)
    
    user = relationship("User", back_populates="cave")
    # Relation 1-à-N avec Etagere
    etageres = relationship("Etagere", backref="cave", lazy=True)

class Etagere(db.Model):
    __tablename__ = 'etageres'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    capacite_max = db.Column(db.Integer, default=50)
    # Clé étrangère vers la Cave
    cave_id = db.Column(db.Integer, db.ForeignKey('caves.id'), nullable=False)
    # Relation 1-à-N avec Exemplaire
    exemplaires = relationship("Exemplaire", backref="etagere", lazy=True)

    def get_current_capacity(self):
        """Calcule le nombre actuel de bouteilles sur cette étagère."""
        return db.session.query(db.func.sum(Exemplaire.quantite)).filter(Exemplaire.etagere_id == self.id).scalar() or 0

class Vin(db.Model):
    __tablename__ = 'vins'
    id = db.Column(db.Integer, primary_key=True)
    domaine = db.Column(db.String(120), nullable=False)
    nom_vin = db.Column(db.String(120), nullable=False)
    type_vin = db.Column(db.String(50), nullable=False) # Rouge, Blanc, Rosé, etc.
    annee = db.Column(db.Integer)
    region = db.Column(db.String(120))

    # Relation 1-à-N avec Exemplaire
    exemplaires = relationship("Exemplaire", backref="vin", lazy=True)

    def get_community_stats(self):
        """Calcule la note moyenne et récupère tous les commentaires pour ce type de Vin."""
        # Note moyenne de la communauté
        avg_note = db.session.query(db.func.avg(Exemplaire.note_perso)).filter(Exemplaire.vin_id == self.id).scalar()
        # Commentaires publics
        comments = db.session.query(Exemplaire.commentaires_perso, User.username).join(Etagere).join(Cave).join(User).filter(
            Exemplaire.vin_id == self.id,
            Exemplaire.commentaires_perso != None,
            Exemplaire.commentaires_perso != ''
        ).all()
        return round(avg_note, 2) if avg_note else None, comments

class Exemplaire(db.Model):
    __tablename__ = 'exemplaires'
    id = db.Column(db.Integer, primary_key=True)
    quantite = db.Column(db.Integer, nullable=False)
    prix_unitaire = db.Column(db.Float)
    note_perso = db.Column(db.Float) # Note de l'utilisateur sur cette bouteille (0-20)
    commentaires_perso = db.Column(db.Text)
    date_ajout = db.Column(db.DateTime, default=datetime.utcnow)

    # Clés étrangères
    vin_id = db.Column(db.Integer, db.ForeignKey('vins.id'), nullable=False)
    etagere_id = db.Column(db.Integer, db.ForeignKey('etageres.id'), nullable=False)


# --- Initialisation de la BDD ---
def create_db():
    """Crée les tables si elles n'existent pas."""
    with app.app_context():
        db.create_all()

# --- Routes d'Authentification ---

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        user_exists = User.query.filter_by(username=username).first()
        if user_exists:
            flash('Ce nom d\'utilisateur est déjà pris.', 'danger')
            return redirect(url_for('register'))

        try:
            # 1. Création de l'utilisateur
            new_user = User(username=username)
            new_user.set_password(password)
            db.session.add(new_user)
            db.session.commit() # IMPORTANT: Commit pour obtenir new_user.id

            # 2. CRÉATION DE LA CAVE ASSOCIÉE
            new_cave = Cave(user_id=new_user.id, name=f"Cave de {new_user.username}")
            db.session.add(new_cave)
            
            # 3. CRÉATION D'UNE ÉTAGÈRE PAR DÉFAUT (Nouveau)
            default_shelf = Etagere(name="Étagère A", capacite_max=50, cave_id=new_cave.id) # Nommé 'A'
            db.session.add(default_shelf)
            
            db.session.commit()
            
            flash('Compte créé avec succès ! Vous pouvez maintenant vous connecter. Une étagère par défaut (Étagère A) a été ajoutée à votre cave.', 'success')
            return redirect(url_for('login'))
        
        except IntegrityError:
            db.session.rollback()
            flash('Erreur lors de la création du compte. Le nom d\'utilisateur pourrait être invalide.', 'danger')
            return redirect(url_for('register'))
        except Exception as e:
            db.session.rollback()
            flash(f'Une erreur inattendue est survenue: {e}', 'danger')
            return redirect(url_for('register'))

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()

        if user and user.check_password(password):
            login_user(user, remember=True)
            flash('Connexion réussie !', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Nom d\'utilisateur ou mot de passe invalide.', 'danger')

    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Vous avez été déconnecté.', 'success')
    return redirect(url_for('login'))

# --- Routes de l'Application ---

@app.route('/', methods=['GET'])
@login_required
def dashboard():
    # FILTRE CRITIQUE : Récupérer la cave appartenant UNIQUEMENT à l'utilisateur actuel
    user_cave = Cave.query.filter_by(user_id=current_user.id).first()
    
    if not user_cave:
        flash('Votre cave n\'a pas été initialisée. Veuillez contacter l\'administrateur.', 'danger')
        # Tente de la créer si elle est manquante après un ancien enregistrement
        new_cave = Cave(user_id=current_user.id, name=f"Cave de {current_user.username}")
        db.session.add(new_cave)
        db.session.commit()
        user_cave = new_cave # Utiliser la nouvelle cave
        
    # FILTRE CRITIQUE : Récupérer les étagères appartenant UNIQUEMENT à cette cave
    shelves = Etagere.query.filter_by(cave_id=user_cave.id).all()
    
    # Récupérer tous les exemplaires de bouteilles de cette cave
    exemplaires = db.session.query(Exemplaire).join(Etagere).filter(Etagere.cave_id == user_cave.id).all()
    
    # Préparer les données pour le rendu
    bottle_data = []
    for ex in exemplaires:
        vin = Vin.query.get(ex.vin_id)
        if vin:
            avg_note, comments = vin.get_community_stats()
            bottle_data.append({
                'id': ex.id,
                'quantite': ex.quantite,
                'domaine': vin.domaine,
                'nom_vin': vin.nom_vin,
                'annee': vin.annee,
                'region': vin.region,
                'type_vin': vin.type_vin,
                'note_perso': ex.note_perso,
                'note_moyenne': avg_note,
                # Correction pour éviter une erreur si l'étagère est supprimée
                'etagere_name': Etagere.query.get(ex.etagere_id).name if Etagere.query.get(ex.etagere_id) else "Inconnue"
            })
    
    # Statistiques rapides
    total_bottles = sum(ex['quantite'] for ex in bottle_data)
    
    return render_template('dashboard.html', 
                           shelves=shelves, 
                           bottle_data=bottle_data,
                           total_bottles=total_bottles,
                           cave_name=user_cave.name)

@app.route('/add_bottle', methods=['GET', 'POST'])
@login_required
def add_bottle():
    # 1. Récupération de la cave de l'utilisateur
    user_cave = Cave.query.filter_by(user_id=current_user.id).first()
    if not user_cave:
        flash('Erreur: Votre cave n\'a pas été trouvée.', 'danger')
        return redirect(url_for('dashboard'))
    
    # 2. Récupération des étagères de cette cave (pour le menu déroulant)
    shelves = Etagere.query.filter_by(cave_id=user_cave.id).all()
    
    # VÉRIFICATION CRITIQUE : Si aucune étagère n'existe, rediriger vers la création d'étagère.
    if not shelves:
        flash("Vous devez d'abord créer au moins une étagère avant d'ajouter des bouteilles.", 'info')
        return redirect(url_for('add_shelf')) # Redirection vers la nouvelle route /add_shelf
    
    if request.method == 'POST':
        # Données du Vin (Type)
        domaine = request.form.get('domaine')
        nom_vin = request.form.get('nom_vin')
        type_vin = request.form.get('type_vin')
        annee_str = request.form.get('annee')
        region = request.form.get('region')
        
        # Données de l'Exemplaire (Lot)
        quantite = int(request.form.get('quantite'))
        etagere_id = request.form.get('etagere_id')
        prix_unitaire_str = request.form.get('prix_unitaire')
        note_perso_str = request.form.get('note_perso')
        commentaires_perso = request.form.get('commentaires_perso')
        
        # Validation Etagère (double vérification que l'étagère appartient bien à la cave)
        target_shelf = Etagere.query.filter_by(id=etagere_id, cave_id=user_cave.id).first()
        if not target_shelf:
            flash("Erreur de sécurité: L'étagère sélectionnée n'appartient pas à votre cave.", 'danger')
            return redirect(url_for('add_bottle'))

        # Conversion et validation des données numériques
        annee = int(annee_str) if annee_str else None
        prix_unitaire = float(prix_unitaire_str) if prix_unitaire_str else None
        note_perso = float(note_perso_str) if note_perso_str else None
        
        # 3. Vérifier/Créer le Vin (Type)
        vin = Vin.query.filter_by(domaine=domaine, nom_vin=nom_vin, annee=annee).first()
        if not vin:
            vin = Vin(
                domaine=domaine, 
                nom_vin=nom_vin, 
                type_vin=type_vin, 
                annee=annee, 
                region=region
            )
            db.session.add(vin)
            db.session.commit()

        # 4. Créer l'Exemplaire (Lot)
        new_exemplaire = Exemplaire(
            vin_id=vin.id,
            etagere_id=target_shelf.id,
            quantite=quantite,
            prix_unitaire=prix_unitaire,
            note_perso=note_perso,
            commentaires_perso=commentaires_perso
        )
        db.session.add(new_exemplaire)
        
        try:
            db.session.commit()
            flash(f'{quantite} bouteille(s) de {nom_vin} ({domaine}, {annee}) ajoutée(s) !', 'success')
            return redirect(url_for('dashboard'))
        except Exception as e:
            db.session.rollback()
            flash(f'Erreur lors de l\'ajout de la bouteille: {e}', 'danger')

    return render_template('add_bottle.html', shelves=shelves, current_year=datetime.now().year)

@app.route('/add_shelf', methods=['GET', 'POST'])
@login_required
def add_shelf():
    user_cave = Cave.query.filter_by(user_id=current_user.id).first()
    if not user_cave:
        flash('Erreur: Votre cave n\'a pas été trouvée.', 'danger')
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        name = request.form.get('name')
        capacite_max = int(request.form.get('capacite_max', 50))
        
        # Création de l'étagère, attachée à la cave de l'utilisateur
        new_shelf = Etagere(name=name, capacite_max=capacite_max, cave_id=user_cave.id)
        db.session.add(new_shelf)
        
        try:
            db.session.commit()
            flash(f'Étagère "{name}" ajoutée à votre cave.', 'success')
            return redirect(url_for('dashboard'))
        except Exception as e:
            db.session.rollback()
            flash(f'Erreur lors de l\'ajout de l\'étagère: {e}', 'danger')

    return render_template('add_shelf.html', cave_name=user_cave.name)

# --- Exécution ---
if __name__ == '__main__':
    # Initialisation de la BDD lors du premier lancement
    if not os.path.exists('cave.db'):
        with app.app_context():
            db.create_all()
            print("Base de données initialisée (cave.db).")

    app.run(debug=True)
