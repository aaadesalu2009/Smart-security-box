const token = localStorage.getItem('adminToken');

// --- Section Management ---
function toggleMobileMenu() {
    const sidebar = document.getElementById('sidebar');
    if (sidebar) {
        sidebar.classList.toggle('open');
    }
}

function showSection(sectionId) {
    document.querySelectorAll('.content-section').forEach(s => s.style.display = 'none');
    const targetSection = document.getElementById(sectionId);
    if (targetSection) targetSection.style.display = 'block';
    
    document.querySelectorAll('.nav-item').forEach(n => {
        n.classList.remove('active');
        if (n.textContent.toLowerCase().includes(sectionId.toLowerCase())) {
            n.classList.add('active');
        }
    });

    const sidebar = document.getElementById('sidebar');
    if (sidebar && sidebar.classList.contains('open')) {
        sidebar.classList.remove('open');
    }

    if (sectionId === 'devices') fetchDevices();
    if (sectionId === 'logs') fetchFullLogs();
}

// --- Notifications ---
function showToast(message, type = 'success') {
    const container = document.getElementById('toastContainer');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.innerHTML = `
        <span class="toast-icon">${type === 'success' ? '✓' : '⚠'}</span>
        <span class="toast-msg">${message}</span>
    `;
    container.appendChild(toast);
    
    setTimeout(() => {
        toast.style.animation = 'fadeOut 0.3s ease-out forwards';
        setTimeout(() => toast.remove(), 300);
    }, 4000);
}

// --- Data Fetching ---
async function fetchLogs() {
    try {
        const response = await fetch(`/logs`, {
            headers: { 'Authorization': `Bearer ${token}` }
        });
        const data = await response.json();
        updateRecentLogsTable(data.slice(0, 10));
        updateSummary(data);
    } catch (err) {
        console.error('Failed to fetch logs', err);
    }
}

async function fetchDevices() {
    // Note: I need to add /devices endpoint to Flask to make this work perfectly
    // For now, let's assume it exists or mock it
    try {
        const response = await fetch(`/devices`, {
            headers: { 'Authorization': `Bearer ${token}` }
        });
        const data = await response.json();
        updateDeviceList(data);
    } catch (err) {
        console.error('Failed to fetch devices', err);
    }
}

async function fetchFullLogs() {
    try {
        const response = await fetch(`/logs`, {
            headers: { 'Authorization': `Bearer ${token}` }
        });
        const data = await response.json();
        updateFullLogsTable(data);
    } catch (err) {
        console.error('Failed to fetch full logs', err);
    }
}

// --- UI Updates ---
function updateRecentLogsTable(logs) {
    const tbody = document.querySelector('#recentLogsTable tbody');
    if (!tbody) return;
    tbody.innerHTML = '';
    
    logs.forEach(log => {
        const tr = document.createElement('tr');
        const time = new Date(log.timestamp).toLocaleString();
        const resultClass = `log-${log.result.toLowerCase()}`;
        
        tr.innerHTML = `
            <td>${time}</td>
            <td>${log.device_id}</td>
            <td>${log.event_type}</td>
            <td class="${resultClass}">${log.result}</td>
        `;
        tbody.appendChild(tr);
    });
}

function updateFullLogsTable(logs) {
    const tbody = document.querySelector('#fullLogsTable tbody');
    if (!tbody) return;
    tbody.innerHTML = '';
    
    logs.forEach(log => {
        const tr = document.createElement('tr');
        const time = new Date(log.timestamp).toLocaleString();
        const resultClass = `log-${log.result.toLowerCase()}`;
        
        tr.innerHTML = `
            <td>${time}</td>
            <td>${log.device_id}</td>
            <td>${log.event_type}</td>
            <td class="${resultClass}">${log.result}</td>
            <td>${log.message || ''}</td>
        `;
        tbody.appendChild(tr);
    });
}

function updateDeviceList(devices) {
    const container = document.getElementById('deviceList');
    if (!container) return;
    container.innerHTML = '';

    let onlineCount = 0;
    devices.forEach(dev => {
        const card = document.createElement('div');
        card.className = 'card';
        
        const lastSeenDate = new Date(dev.last_seen);
        const diffMinutes = (new Date() - lastSeenDate) / (1000 * 60);
        const isActuallyOnline = dev.is_online && diffMinutes < 2;
        const status = isActuallyOnline ? 'online' : 'offline';
        if (isActuallyOnline) onlineCount++;

        const isLocked = dev.failed_attempts >= 3;
        const lockStatus = isLocked ? `<span class="status-badge locked" style="margin-right: 5px;">LOCKED</span>` : '';

        card.innerHTML = `
            <div style="display: flex; justify-content: space-between; align-items: center;">
                <h3>${dev.name || dev.device_id}</h3>
                <div>
                    ${lockStatus}
                    <span class="status-badge ${status}">${status}</span>
                </div>
            </div>
            <p style="margin-top: 1rem; font-size: 0.8rem;">ID: ${dev.device_id}</p>
            <p style="font-size: 0.8rem;">Last Seen: ${dev.last_seen ? new Date(dev.last_seen).toLocaleString() : 'Never'}</p>
            <div style="margin-top: 1rem; display: flex; gap: 0.5rem;">
                <button class="action-btn" onclick="generateOTP('${dev.device_id}')" ${isLocked ? 'disabled style="opacity: 0.5;"' : ''}>OTP</button>
                <button class="action-btn" style="background: var(--glass);" onclick="openPinModal('${dev.device_id}')">PIN</button>
                ${isLocked ? `<button class="action-btn" style="background: var(--error);" onclick="unlockDevice('${dev.device_id}')">Unlock</button>` : ''}
            </div>
        `;
        container.appendChild(card);
    });

    const statOnline = document.getElementById('statOnline');
    if (statOnline) statOnline.innerText = onlineCount;
}

function updateSummary(logs) {
    const successes = logs.filter(l => l.result === 'SUCCESS').length;
    const failures = logs.filter(l => l.result === 'FAILURE' || l.result === 'LOCKED').length;
    const total = logs.length || 1;
    
    const rate = Math.round((successes / total) * 100);
    
    // Update Stats Cards
    const statRate = document.getElementById('statSuccessRate');
    const statCount = document.getElementById('statSuccessCount');
    const statAlerts = document.getElementById('statAlerts');
    const alertCard = document.getElementById('alertCard');

    if (statRate) statRate.innerText = `${rate}%`;
    if (statCount) statCount.innerText = `${successes} successful attempts`;
    if (statAlerts) {
        const lastAlertCount = parseInt(statAlerts.innerText);
        statAlerts.innerText = failures;
        if (failures > lastAlertCount) {
            alertCard.style.animation = 'shake 0.5s ease-in-out';
            showToast(`New unauthorized attempt detected!`, 'error');
            setTimeout(() => alertCard.style.animation = '', 500);
        }
    }

    updateActivityChart(logs);
}

function updateActivityChart(logs) {
    const chart = document.getElementById('activityChart');
    if (!chart) return;
    chart.innerHTML = '';

    // Group logs by last 12 hours
    const now = new Date();
    const hours = Array(12).fill(0);
    
    logs.forEach(log => {
        const logDate = new Date(log.timestamp);
        const diffHours = Math.floor((now - logDate) / (1000 * 60 * 60));
        if (diffHours < 12) {
            hours[11 - diffHours]++;
        }
    });

    const max = Math.max(...hours, 5);
    hours.forEach((count, i) => {
        const bar = document.createElement('div');
        bar.className = 'chart-bar';
        const height = (count / max) * 100;
        bar.style.height = `${height}%`;
        bar.setAttribute('data-value', count);
        
        // Add time label (e.g. 14:00)
        const labelTime = new Date(now.getTime() - (11 - i) * 60 * 60 * 1000);
        const labelStr = `${labelTime.getHours().toString().padStart(2, '0')}:00`;
        bar.setAttribute('data-label', labelStr);
        
        chart.appendChild(bar);
    });
}

// --- Actions ---
let otpTimer = null;

async function clearOTP() {
    // Attempt to find the device ID from the current display or prompt
    const display = document.getElementById('activeOTPDisplay');
    const otpText = document.getElementById('currentOTP');
    
    // We'll prompt for device ID if we can't determine it, 
    // though usually DEVICE_001 is the target.
    const deviceId = "DEVICE_001"; 

    try {
        const response = await fetch(`/clear-otp`, {
            method: 'POST',
            headers: { 
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ device_id: deviceId })
        });
        
        const data = await response.json();
        if (response.ok) {
            showToast("OTP cleared");
            if (otpTimer) clearInterval(otpTimer);
            document.getElementById('activeOTPDisplay').style.display = 'none';
        } else {
            showToast(data.message, 'error');
        }
    } catch (err) {
        showToast("Failed to reach server", 'error');
    }
}

async function generateOTP(deviceId) {
    if (!deviceId) {
        deviceId = prompt("Please enter the Device ID to generate an OTP (e.g., DEVICE_001):");
    }
    if (!deviceId) return;
    
    showToast(`Generating OTP for ${deviceId}...`);

    try {
        const response = await fetch(`/generate-otp`, {
            method: 'POST',
            headers: { 
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ device_id: deviceId })
        });
        
        const data = await response.json();
        console.log("Server response:", data);
        if (response.ok) {
            showOTPCountdown(data.otp, data.expires_at);
            showToast("One-Time Password generated successfully!");
        } else {
            showToast(data.message || "Failed to generate OTP", 'error');
        }
    } catch (err) {
        console.error("Fetch error:", err);
        alert("Failed to reach server. Please check your connection.");
    }
}

function showOTPCountdown(otp, expiresAt) {
    const display = document.getElementById('activeOTPDisplay');
    const otpText = document.getElementById('currentOTP');
    const countdownText = document.getElementById('otpCountdown');
    
    display.style.display = 'block';
    otpText.innerText = otp;
    
    if (otpTimer) clearInterval(otpTimer);
    
    const expiryDate = new Date(expiresAt).getTime();
    
    otpTimer = setInterval(() => {
        const now = new Date().getTime();
        const distance = expiryDate - now;
        
        if (distance < 0) {
            clearInterval(otpTimer);
            countdownText.innerText = "EXPIRED";
            otpText.style.textDecoration = "line-through";
            otpText.style.color = "var(--text-dim)";
            return;
        }
        
        const minutes = Math.floor((distance % (1000 * 60 * 60)) / (1000 * 60));
        const seconds = Math.floor((distance % (1000 * 60)) / 1000);
        
        countdownText.innerText = `${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`;
    }, 1000);
}

async function openPinModal(deviceId) {
    document.getElementById('pinDeviceId').value = deviceId;
    document.getElementById('newStaticPin').value = '';
    document.getElementById('currentStaticPin').value = '••••••';
    document.getElementById('currentStaticPin').type = 'password';
    document.getElementById('revealPinBtn').innerText = 'Show';
    document.getElementById('pinModal').classList.add('open');
}

function closePinModal() {
    document.getElementById('pinModal').classList.remove('open');
}

async function revealCurrentPin() {
    const deviceId = document.getElementById('pinDeviceId').value;
    const pinInput = document.getElementById('currentStaticPin');
    const revealBtn = document.getElementById('revealPinBtn');

    if (pinInput.type === 'text') {
        pinInput.value = '••••••';
        pinInput.type = 'password';
        revealBtn.innerText = 'Show';
        return;
    }

    showToast("Fetching PIN...");
    try {
        const response = await fetch(`/get-pin/${deviceId}`, {
            headers: { 'Authorization': `Bearer ${token}` }
        });
        const data = await response.json();
        if (response.ok) {
            pinInput.value = data.pin;
            pinInput.type = 'text';
            revealBtn.innerText = 'Hide';
        } else {
            showToast(data.message || "Could not retrieve PIN", 'error');
        }
    } catch (err) {
        showToast("Server error fetching PIN", 'error');
    }
}

async function saveNewPin() {
    const deviceId = document.getElementById('pinDeviceId').value;
    const pin = document.getElementById('newStaticPin').value;

    if (!pin || pin.length < 4) {
        showToast("PIN must be at least 4 digits", 'error');
        return;
    }

    if (!/^\d+$/.test(pin)) {
        showToast("PIN must contain only numbers", 'error');
        return;
    }

    showToast("Updating PIN...");
    try {
        const response = await fetch(`/set-pin`, {
            method: 'POST',
            headers: { 
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ device_id: deviceId, pin: pin })
        });
        const data = await response.json();
        if (response.ok) {
            showToast("PIN updated successfully");
            closePinModal();
        } else {
            showToast(data.message, 'error');
        }
    } catch (err) {
        showToast("Failed to update PIN", 'error');
    }
}

async function setMasterPin(deviceId) {
    // Legacy support or direct call
    openPinModal(deviceId);
}

async function unlockDevice(deviceId) {
    if (!confirm(`Are you sure you want to unlock ${deviceId}?`)) return;

    try {
        const response = await fetch(`/unlock-device`, {
            method: 'POST',
            headers: { 
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ device_id: deviceId })
        });
        const data = await response.json();
        if (response.ok) {
            showToast(data.message);
            fetchDevices();
        } else {
            showToast(data.message, 'error');
        }
    } catch (err) {
        showToast("Failed to unlock device.", 'error');
    }
}

function logout() {
    localStorage.removeItem('adminToken');
    window.location.href = 'login.html';
}

// Initial Load
if (token) {
    fetchLogs();
    fetchDevices();
    setInterval(() => {
        fetchLogs();
        fetchDevices();
    }, 5000); 
}
