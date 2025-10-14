// Game functionality

let gameActive = false;
let currentBet = 0;

function setBet(amount) {
    currentBet = amount;
    startGame();
}

function startGameWithCustomBet() {
    const customBetInput = document.getElementById('custom-bet');
    const amount = parseFloat(customBetInput.value);
    
    if (!amount || amount <= 0) {
        alert('Please enter a valid bet amount');
        return;
    }
    
    currentBet = amount;
    startGame();
}

function startGame() {
    if (currentBet <= 0) {
        alert('Please select a bet amount');
        return;
    }
    
    fetch('/api/start_game', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        },
        body: JSON.stringify({ bet: currentBet })
    })
    .then(response => response.json())
    .then(data => {
        if (data.error) {
            alert(data.error);
            return;
        }
        
        gameActive = true;
        
        // Update UI
        document.getElementById('bet-section').style.display = 'none';
        document.getElementById('action-section').style.display = 'flex';
        document.getElementById('result-section').style.display = 'none';
        
        // Display cards
        displayCards('player', data.player_cards[0]);
        displayCards('dealer', data.dealer_cards);
        
        // Update values
        document.getElementById('player-value').textContent = data.player_value;
        document.getElementById('dealer-value').textContent = '?';
        
        // Update balance
        document.getElementById('balance').textContent = data.balance.toFixed(2);
        
        // Get and display recommendation
        getRecommendation();
        
        // Check for blackjack
        if (data.player_value === 21) {
            setTimeout(() => stand(), 500);
        }
    })
    .catch(error => {
        console.error('Error:', error);
        alert('Failed to start game');
    });
}

function hit() {
    if (!gameActive) return;
    
    fetch('/api/hit', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        }
    })
    .then(response => response.json())
    .then(data => {
        if (data.error) {
            alert(data.error);
            return;
        }
        
        // Display cards
        displayCards('player', data.player_cards[0]);
        
        // Update value
        document.getElementById('player-value').textContent = data.player_value;
        document.getElementById('balance').textContent = data.balance.toFixed(2);
        
        // Check if game is over
        if (data.game_over) {
            gameActive = false;
            hideRecommendation();
            endGame('You Busted! Dealer Wins', 'lose');
        } else {
            // Update recommendation after hit
            getRecommendation();
        }
    })
    .catch(error => {
        console.error('Error:', error);
        alert('Failed to hit');
    });
}

function stand() {
    if (!gameActive) return;
    
    hideRecommendation();
    
    fetch('/api/stand', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        }
    })
    .then(response => response.json())
    .then(data => {
        if (data.error) {
            alert(data.error);
            return;
        }
        
        gameActive = false;
        
        // Display dealer's cards
        displayCards('dealer', data.dealer_cards);
        
        // Update values
        document.getElementById('dealer-value').textContent = data.dealer_value;
        document.getElementById('player-value').textContent = data.player_value;
        document.getElementById('balance').textContent = data.balance.toFixed(2);
        
        // Show result
        let resultText = '';
        let resultClass = '';
        
        if (data.result === 'win') {
            if (data.player_value === 21 && data.player_cards) {
                resultText = '🎉 BLACKJACK! Winner Winner Chicken Dinner! 🎉';
            } else {
                resultText = '🎉 You Win! 🎉';
            }
            resultClass = 'win';
        } else if (data.result === 'lose') {
            resultText = '😔 Dealer Wins';
            resultClass = 'lose';
        } else if (data.result === 'push') {
            resultText = '🤝 Push - It\'s a Tie!';
            resultClass = 'push';
        }
        
        endGame(resultText, resultClass);
    })
    .catch(error => {
        console.error('Error:', error);
        alert('Failed to stand');
    });
}

function endGame(message, resultClass) {
    document.getElementById('action-section').style.display = 'none';
    document.getElementById('result-section').style.display = 'block';
    
    const resultText = document.getElementById('result-text');
    resultText.textContent = message;
    resultText.className = resultClass;
}

function newGame() {
    // Reset UI
    document.getElementById('bet-section').style.display = 'block';
    document.getElementById('action-section').style.display = 'none';
    document.getElementById('result-section').style.display = 'none';
    hideRecommendation();
    
    // Clear cards
    document.getElementById('player-cards').innerHTML = '';
    document.getElementById('dealer-cards').innerHTML = '';
    
    // Reset values
    document.getElementById('player-value').textContent = '-';
    document.getElementById('dealer-value').textContent = '-';
    
    // Clear custom bet
    document.getElementById('custom-bet').value = '';
    
    gameActive = false;
    currentBet = 0;
}

function displayCards(player, cards) {
    const container = document.getElementById(`${player}-cards`);
    container.innerHTML = '';
    
    cards.forEach(card => {
        const cardElement = document.createElement('div');
        
        if (card === 'hidden') {
            cardElement.className = 'card-hidden';
            cardElement.textContent = '🂠';
        } else {
            cardElement.className = 'card';
            
            // Check if card is red (hearts or diamonds)
            if (card.includes('Heart') || card.includes('Diamond')) {
                cardElement.classList.add('red');
            }
            
            // Format card display
            const parts = card.split(' of ');
            const value = parts[0];
            const suit = parts[1];
            
            // Get suit symbol
            let suitSymbol = '';
            if (suit.includes('Heart')) suitSymbol = '♥';
            else if (suit.includes('Diamond')) suitSymbol = '♦';
            else if (suit.includes('Club')) suitSymbol = '♣';
            else if (suit.includes('Spade')) suitSymbol = '♠';
            
            cardElement.innerHTML = `<div style="font-size: 1.2em;">${value}</div><div style="font-size: 2em;">${suitSymbol}</div>`;
        }
        
        container.appendChild(cardElement);
    });
}

function getRecommendation() {
    fetch('/api/get_recommendation', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        }
    })
    .then(response => response.json())
    .then(data => {
        if (data.recommendation) {
            document.getElementById('recommendation').textContent = data.recommendation;
            document.getElementById('recommendation-box').style.display = 'flex';
        }
    })
    .catch(error => console.error('Error fetching recommendation:', error));
}

function hideRecommendation() {
    document.getElementById('recommendation-box').style.display = 'none';
}

// Update balance periodically
setInterval(function() {
    if (!gameActive) {
        fetch('/api/balance')
            .then(response => response.json())
            .then(data => {
                document.getElementById('balance').textContent = data.balance.toFixed(2);
            })
            .catch(error => console.error('Error fetching balance:', error));
    }
}, 5000);
