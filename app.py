from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = 'blackjack-casino-secret-key-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///casino.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Length is the only rule for a new password; signing in never checks it.
MIN_PASSWORD = 8
MAX_PASSWORD = 256

# User Model
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    balance = db.Column(db.Float, default=10000.0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def get_tier(self):
        if self.balance >= 100000:
            return {'name': 'Platinum', 'color': '#E5E4E2', 'icon': '💎'}
        elif self.balance >= 50000:
            return {'name': 'Gold', 'color': '#FFD700', 'icon': '👑'}
        elif self.balance >= 20000:
            return {'name': 'Silver', 'color': '#C0C0C0', 'icon': '⭐'}
        else:
            return {'name': 'Bronze', 'color': '#CD7F32', 'icon': '🔶'}

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Routes
@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('casino'))
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('casino'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password') or ''
        
        if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
            flash(f'Password must be {MIN_PASSWORD} to {MAX_PASSWORD} characters.', 'error')
            return redirect(url_for('register'))
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists!', 'error')
            return redirect(url_for('register'))
        
        user = User(username=username)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html', min_password=MIN_PASSWORD, max_password=MAX_PASSWORD)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('casino'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        user = User.query.filter_by(username=username).first()
        
        if user and user.check_password(password):
            login_user(user)
            return redirect(url_for('casino'))
        
        flash('Invalid username or password!', 'error')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/casino')
@login_required
def casino():
    tier = current_user.get_tier()
    return render_template('casino.html', user=current_user, tier=tier)

@app.route('/game')
@login_required
def game():
    tier = current_user.get_tier()
    return render_template('game.html', user=current_user, tier=tier)

@app.route('/reset_balance', methods=['POST'])
@login_required
def reset_balance():
    current_user.balance = 10000.0
    db.session.commit()
    flash('Balance reset to $10,000!', 'success')
    return redirect(url_for('casino'))

# Game API endpoints
@app.route('/api/start_game', methods=['POST'])
@login_required
def start_game():
    from Deck import Deck
    from Player import Player
    from Dealer import Dealer
    
    bet_amount = float(request.json.get('bet', 100))
    
    if bet_amount > current_user.balance or bet_amount <= 0:
        return jsonify({'error': 'Invalid bet amount'}), 400
    
    # Initialize game components
    deck = Deck()
    player = Player(current_user.username, current_user.balance)
    dealer = Dealer()
    
    # Set bet
    player.setBetAmount(bet_amount)
    
    # Deal initial cards
    for _ in range(2):
        player._drawCard(deck.drawCard())
        dealer._drawCard(deck.drawCard())
    
    # Store game state in session
    session['bet_amount'] = bet_amount
    session['player_cards'] = [[str(card) for card in player.hands.get(0).cards]]
    session['dealer_cards'] = [str(dealer.hand.cards[0]), 'hidden']
    session['player_value'] = player.hands.get(0).handValue()
    session['game_active'] = True
    
    return jsonify({
        'player_cards': session['player_cards'],
        'dealer_cards': session['dealer_cards'],
        'player_value': session['player_value'],
        'balance': current_user.balance
    })

@app.route('/api/hit', methods=['POST'])
@login_required
def hit():
    from Deck import Deck
    from Card import Card
    
    if not session.get('game_active'):
        return jsonify({'error': 'No active game'}), 400
    
    deck = Deck()
    card = deck.drawCard()
    
    # Add card to player's hand
    if 'player_cards' not in session:
        session['player_cards'] = [[]]
    
    session['player_cards'][0].append(str(card))
    
    # Calculate new value
    from Hand import Hand
    hand = Hand()
    for card_str in session['player_cards'][0]:
        # Parse card string and recreate card
        parts = card_str.split(' of ')
        value = parts[0].lower()
        suit = parts[1].replace('s', '').lower()
        new_card = Card(value, suit)
        hand.drawCard(new_card)
    
    player_value = hand.handValue()
    session['player_value'] = player_value
    
    # Check for bust
    if player_value > 21:
        session['game_active'] = False
        current_user.balance -= session['bet_amount']
        db.session.commit()
        
        return jsonify({
            'player_cards': session['player_cards'],
            'player_value': player_value,
            'balance': current_user.balance,
            'game_over': True,
            'result': 'bust'
        })
    
    return jsonify({
        'player_cards': session['player_cards'],
        'player_value': player_value,
        'balance': current_user.balance
    })

@app.route('/api/stand', methods=['POST'])
@login_required
def stand():
    from Deck import Deck
    from Card import Card
    from Hand import Hand
    
    if not session.get('game_active'):
        return jsonify({'error': 'No active game'}), 400
    
    # Reveal dealer's hidden card
    dealer_cards = session.get('dealer_cards', [])
    
    # Parse dealer cards
    dealer_hand = Hand()
    for card_str in dealer_cards:
        if card_str != 'hidden':
            parts = card_str.split(' of ')
            value = parts[0].lower()
            suit = parts[1].replace('s', '').lower()
            card = Card(value, suit)
            dealer_hand.drawCard(card)
    
    # Dealer draws until 17 or higher
    deck = Deck()
    while dealer_hand.handValue() < 17:
        card = deck.drawCard()
        dealer_hand.drawCard(card)
        dealer_cards.append(str(card))
    
    dealer_value = dealer_hand.handValue()
    player_value = session.get('player_value', 0)
    
    # Determine winner
    bet_amount = session.get('bet_amount', 0)
    result = ''
    
    if dealer_value > 21:
        current_user.balance += bet_amount
        result = 'win'
    elif dealer_value > player_value:
        current_user.balance -= bet_amount
        result = 'lose'
    elif player_value > dealer_value:
        current_user.balance += bet_amount
        result = 'win'
    else:
        result = 'push'
    
    db.session.commit()
    session['game_active'] = False
    
    return jsonify({
        'dealer_cards': dealer_cards,
        'dealer_value': dealer_value,
        'player_value': player_value,
        'balance': current_user.balance,
        'result': result,
        'game_over': True
    })

@app.route('/api/balance')
@login_required
def get_balance():
    return jsonify({
        'balance': current_user.balance,
        'tier': current_user.get_tier()
    })

def get_basic_strategy_recommendation(player_value, dealer_upcard_value, has_ace, can_double=True):
    """
    Returns the optimal play based on Basic Strategy for Blackjack
    """
    # Handle soft hands (hands with an Ace counted as 11)
    if has_ace and player_value <= 21:
        # Soft totals (A,2 through A,9)
        if player_value == 19 or player_value == 20 or player_value == 21:
            return 'Stand'
        elif player_value == 18:
            if dealer_upcard_value >= 9:
                return 'Hit'
            elif dealer_upcard_value >= 3 and dealer_upcard_value <= 6 and can_double:
                return 'Double Down (or Hit)'
            else:
                return 'Stand'
        elif player_value == 17:
            if dealer_upcard_value >= 3 and dealer_upcard_value <= 6 and can_double:
                return 'Double Down (or Hit)'
            else:
                return 'Hit'
        elif player_value >= 13 and player_value <= 16:
            if dealer_upcard_value >= 4 and dealer_upcard_value <= 6 and can_double:
                return 'Double Down (or Hit)'
            else:
                return 'Hit'
        else:
            return 'Hit'
    
    # Hard totals
    if player_value >= 17:
        return 'Stand'
    elif player_value >= 13 and player_value <= 16:
        if dealer_upcard_value >= 2 and dealer_upcard_value <= 6:
            return 'Stand'
        else:
            return 'Hit'
    elif player_value == 12:
        if dealer_upcard_value >= 4 and dealer_upcard_value <= 6:
            return 'Stand'
        else:
            return 'Hit'
    elif player_value == 11:
        if can_double:
            return 'Double Down'
        else:
            return 'Hit'
    elif player_value == 10:
        if dealer_upcard_value >= 2 and dealer_upcard_value <= 9 and can_double:
            return 'Double Down'
        else:
            return 'Hit'
    elif player_value == 9:
        if dealer_upcard_value >= 3 and dealer_upcard_value <= 6 and can_double:
            return 'Double Down'
        else:
            return 'Hit'
    else:
        return 'Hit'

@app.route('/api/get_recommendation', methods=['POST'])
@login_required
def get_recommendation():
    """
    Get Basic Strategy recommendation for the current game state
    """
    if not session.get('game_active'):
        return jsonify({'error': 'No active game'}), 400
    
    from Card import Card
    from Hand import Hand
    
    player_cards = session.get('player_cards', [[]])[0]
    dealer_cards = session.get('dealer_cards', [])
    
    if not player_cards or not dealer_cards:
        return jsonify({'error': 'Invalid game state'}), 400
    
    # Parse player cards to check for ace and calculate value
    hand = Hand()
    has_ace_as_11 = False
    
    for card_str in player_cards:
        parts = card_str.split(' of ')
        value = parts[0].lower()
        suit = parts[1].replace('s', '').lower()
        card = Card(value, suit)
        hand.drawCard(card)
    
    player_value = hand.handValue()
    
    # Check if hand has an Ace counted as 11
    for card in hand.cards:
        if card.value == 'ace' and card.trueValue == 11:
            has_ace_as_11 = True
            break
    
    # Parse dealer's upcard
    dealer_upcard_str = dealer_cards[0]
    parts = dealer_upcard_str.split(' of ')
    dealer_value_str = parts[0].lower()
    dealer_suit = parts[1].replace('s', '').lower()
    dealer_card = Card(dealer_value_str, dealer_suit)
    dealer_upcard_value = dealer_card.trueValue
    
    # Can only double on first two cards
    can_double = len(player_cards) == 2
    
    recommendation = get_basic_strategy_recommendation(
        player_value, 
        dealer_upcard_value, 
        has_ace_as_11,
        can_double
    )
    
    return jsonify({
        'recommendation': recommendation,
        'player_value': player_value,
        'dealer_upcard': dealer_upcard_value
    })

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True, host='0.0.0.0', port=5000)
