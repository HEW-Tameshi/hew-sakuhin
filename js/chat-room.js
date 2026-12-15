const form = document.querySelector('#messageForm');
const input = document.querySelector('#messageInput');
const messageList = document.querySelector('#messageList');
const callDialog = document.querySelector('#callDialog');
const callButton = document.querySelector('#callButton');
const toast = document.querySelector('#toast');

const chatTitleEl = document.querySelector('#chat-title');
const chatCategoryEl = document.querySelector('.chat-heading .category');

const notice = document.querySelector('#chatGoatNotice');
const goatImg = document.querySelector('#chatGoatImg');
const messageEl = document.querySelector('#chatGoatMessage');
const minutesEl = document.querySelector('#remainingMinutes');
const extendPrompt = document.querySelector('#goatExtendPrompt');
const extendYesBtn = document.querySelector('#extendYesBtn');
const extendNoBtn = document.querySelector('#extendNoBtn');

// 延長オーバーレイ要素（出品側：時間指定 / 購入者側：同意確認）
const extendRequestDialog = document.querySelector('#extendRequestDialog');
const closeExtendRequestBtn = document.querySelector('#closeExtendRequest');
const cancelExtendRequestBtn = document.querySelector('#cancelExtendRequest');
const submitExtendRequestBtn = document.querySelector('#submitExtendRequest');
const extendPresets = document.querySelectorAll('.extend-preset-btn');
const extendMinutesInput = document.querySelector('#extendMinutesInput');
const extendUnitRateEl = document.querySelector('#extendUnitRate');
const extendCalculatedPointEl = document.querySelector('#extendCalculatedPoint');
const extendRequestErrorEl = document.querySelector('#extendRequestError');

const extendConsentDialog = document.querySelector('#extendConsentDialog');
const closeExtendConsentBtn = document.querySelector('#closeExtendConsent');
const declineExtendBtn = document.querySelector('#declineExtendBtn');
const approveExtendBtn = document.querySelector('#approveExtendBtn');
const extendConsentDescEl = document.querySelector('#extendConsentDesc');
const consentMinutesEl = document.querySelector('#consentMinutes');
const consentPointEl = document.querySelector('#consentPoint');
const consentBalanceRowEl = document.querySelector('#consentBalanceRow');
const consentBalanceTextEl = document.querySelector('#consentBalanceText');
const extendConsentErrorEl = document.querySelector('#extendConsentError');

const api = window.KokoroApi || null;
const urlParams = new URLSearchParams(window.location.search);

// チャット・通話・延長のセッション状態
const chatState = {
  chatCode: urlParams.get('chat_code') || '',
  matchingId: parseInt(urlParams.get('matching_id') || '', 10) || null,
  userRole: urlParams.get('role') || 'buyer', // 'seller' | 'buyer'
  unitPointPerMin: 10,
  desiredDuration: 5,
  letterPoint: 50,
  buyerBalance: null,
  activeCallId: null,
  pendingExtension: null,
  ws: null,
  connectedBackend: false,
  isTimeUp: false,
};

let remainingSeconds = 5 * 60;
let countdownId = null;

function formatClockTime(isoOrDate) {
  const date = isoOrDate ? new Date(isoOrDate) : new Date();
  if (Number.isNaN(date.getTime())) return '';
  return new Intl.DateTimeFormat('ja-JP', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date);
}

function resizeInput() {
  input.style.height = 'auto';
  input.style.height = `${Math.min(input.scrollHeight, 116)}px`;
}

function showToast(message) {
  toast.textContent = message;
  toast.classList.add('is-visible');
  window.clearTimeout(showToast.timer);
  showToast.timer = window.setTimeout(() => toast.classList.remove('is-visible'), 3000);
}

function appendMessageBubble({ text, isMine, sentAt, senderLabel, messageCode }) {
  if (messageCode && messageList.querySelector(`[data-message-code="${messageCode}"]`)) {
    return;
  }

  const row = document.createElement('article');
  row.className = `message-row ${isMine ? 'message-row--me' : 'message-row--other'}`;
  if (messageCode) {
    row.dataset.messageCode = messageCode;
  }

  if (!isMine) {
    const speaker = document.createElement('div');
    speaker.className = 'speaker';
    speaker.setAttribute('aria-hidden', 'true');
    speaker.textContent = (senderLabel || '相手').slice(0, 3);
    row.appendChild(speaker);
  }

  const content = document.createElement('div');
  const bubble = document.createElement('div');
  const time = document.createElement('time');

  bubble.className = `bubble ${isMine ? 'bubble--me' : 'bubble--other'}`;
  bubble.textContent = text;
  time.textContent = formatClockTime(sentAt);

  content.append(bubble, time);
  row.append(content);
  messageList.append(row);
  messageList.scrollTo({ top: messageList.scrollHeight, behavior: 'smooth' });
}

async function sendMessage() {
  const text = input.value.trim();
  if (!text) return;

  if (chatState.connectedBackend && chatState.chatCode && api) {
    try {
      const saved = await api.request(`/api/chats/${encodeURIComponent(chatState.chatCode)}/messages`, {
        method: 'POST',
        body: { message: text },
      });
      appendMessageBubble({
        text: saved.message,
        isMine: true,
        sentAt: saved.sent_at,
        messageCode: saved.message_code,
      });
      input.value = '';
      resizeInput();
      input.focus();
      return;
    } catch (err) {
      showToast(err.message || 'メッセージの送信に失敗しました');
      return;
    }
  }

  // 未ログイン／デモモード時は画面ローカルへ追加
  appendMessageBubble({ text, isMine: true });
  input.value = '';
  resizeInput();
  input.focus();
}

// ---------- AI分析画面への遷移（終了時に「いいえ」または延長辞退） ----------
async function goToAiAnalysisScreen() {
  if (chatState.activeCallId && chatState.connectedBackend && api) {
    try {
      await api.request(`/api/calls/${chatState.activeCallId}/end`, { method: 'POST' });
    } catch (_err) {
      // 通話終了済みの場合はそのまま遷移
    }
    chatState.activeCallId = null;
  }

  const targetUrl = chatState.matchingId
    ? `review2.html?matching_id=${encodeURIComponent(chatState.matchingId)}`
    : 'review2.html';
  window.location.href = targetUrl;
}

// ---------- 残り時間タイマー＆終了時のヤギ延長プロンプト ----------
function renderRemaining() {
  if (!notice || !messageEl || !minutesEl) return;

  if (remainingSeconds <= 0) {
    chatState.isTimeUp = true;
    notice.classList.add('is-ending', 'is-ended');
    if (extendPrompt) {
      extendPrompt.hidden = false;
    }
    return;
  }

  chatState.isTimeUp = false;
  notice.classList.remove('is-ended');
  if (extendPrompt) {
    extendPrompt.hidden = true;
  }

  const minutesLeft = Math.ceil(remainingSeconds / 60);
  minutesEl.textContent = String(minutesLeft);
  notice.classList.toggle('is-ending', minutesLeft <= 1);
}

function startCountdown(seconds) {
  if (countdownId) {
    window.clearInterval(countdownId);
  }
  remainingSeconds = Math.max(0, Math.floor(seconds));
  renderRemaining();

  if (remainingSeconds <= 0) {
    return;
  }

  countdownId = window.setInterval(() => {
    remainingSeconds = Math.max(0, remainingSeconds - 1);
    renderRemaining();
    if (remainingSeconds === 0) {
      window.clearInterval(countdownId);
      countdownId = null;
      const label = chatState.activeCallId
        ? '通話の終了時間になりました！ヤギの吹き出しから延長を選択できます。'
        : '終了時間になりました！ヤギの吹き出しから延長を選択できます。';
      showToast(label);
    }
  }, 1000);
}

let lastAppliedExtensionKey = '';

function applyExtensionMinutes(addMinutes, extensionKey) {
  if (extensionKey && lastAppliedExtensionKey === extensionKey) {
    return;
  }
  if (extensionKey) {
    lastAppliedExtensionKey = extensionKey;
  }
  const mins = Math.max(1, parseInt(addMinutes, 10) || 5);
  chatState.pendingExtension = null;
  chatState.desiredDuration += mins;
  if (extendRequestDialog && extendRequestDialog.open) extendRequestDialog.close();
  if (extendConsentDialog && extendConsentDialog.open) extendConsentDialog.close();
  startCountdown(remainingSeconds + mins * 60);
  showToast(`${mins}分延長しました！引き続きお話しください。`);
}

// ---------- 出品側：延長時間指定オーバーレイ ----------
function computeExtensionPoints(minutes) {
  const mins = Math.max(1, Math.min(60, parseInt(minutes, 10) || 1));
  return mins * Math.max(1, chatState.unitPointPerMin);
}

function updateExtendCalculator(minutes) {
  const mins = Math.max(1, Math.min(60, parseInt(minutes, 10) || 1));
  if (extendMinutesInput) {
    extendMinutesInput.value = String(mins);
  }
  extendPresets.forEach((btn) => {
    btn.classList.toggle('is-selected', Number(btn.dataset.minutes) === mins);
  });
  const pts = computeExtensionPoints(mins);
  if (extendUnitRateEl) {
    extendUnitRateEl.textContent = `${chatState.unitPointPerMin}pt / 分`;
  }
  if (extendCalculatedPointEl) {
    extendCalculatedPointEl.textContent = `${pts.toLocaleString('ja-JP')}pt`;
  }
}

function openExtendRequestDialog() {
  if (!extendRequestDialog) return;
  if (extendRequestErrorEl) {
    extendRequestErrorEl.hidden = true;
    extendRequestErrorEl.textContent = '';
  }
  updateExtendCalculator(extendMinutesInput ? extendMinutesInput.value : 10);
  if (!extendRequestDialog.open) {
    extendRequestDialog.showModal();
  }
}

// ---------- チャット相手（購入者側）：延長同意オーバーレイ ----------
function openExtendConsentDialog(extensionInfo) {
  if (!extendConsentDialog) return;
  const info = extensionInfo || {
    extend_minutes: 10,
    extension_point: computeExtensionPoints(10),
  };
  chatState.pendingExtension = info;

  const mins = Number(info.extend_minutes || 10);
  const pts = Number(info.extension_point || computeExtensionPoints(mins));

  if (consentMinutesEl) consentMinutesEl.textContent = `${mins}分`;
  if (consentPointEl) consentPointEl.textContent = `${pts.toLocaleString('ja-JP')}pt`;

  if (extendConsentDescEl) {
    extendConsentDescEl.textContent = chatState.activeCallId
      ? '通話・チャットの延長申請が届いています。消費ポイントをご確認のうえ選択してください。'
      : '出品側から延長の申請が届いています。消費ポイントをご確認のうえ選択してください。';
  }

  if (extendConsentErrorEl) {
    extendConsentErrorEl.hidden = true;
    extendConsentErrorEl.textContent = '';
  }

  // 残高がわかる場合は延長前後の残高を表示
  const userBalance = chatState.buyerBalance;
  if (consentBalanceRowEl && consentBalanceTextEl) {
    if (typeof userBalance === 'number') {
      const after = userBalance - pts;
      consentBalanceRowEl.hidden = false;
      consentBalanceTextEl.textContent =
        after >= 0
          ? `${userBalance.toLocaleString('ja-JP')}pt → ${after.toLocaleString('ja-JP')}pt`
          : `${userBalance.toLocaleString('ja-JP')}pt（${Math.abs(after)}pt 不足）`;
      if (approveExtendBtn) {
        approveExtendBtn.disabled = after < 0;
      }
      if (after < 0 && extendConsentErrorEl) {
        extendConsentErrorEl.textContent = 'ポイントが不足しています。ポイント購入後に再度お試しください。';
        extendConsentErrorEl.hidden = false;
      }
    } else {
      consentBalanceRowEl.hidden = true;
      if (approveExtendBtn) approveExtendBtn.disabled = false;
    }
  }

  if (!extendConsentDialog.open) {
    extendConsentDialog.showModal();
  }
}

// ヤギの「はい」「いいえ」イベント
if (extendNoBtn) {
  extendNoBtn.addEventListener('click', () => {
    goToAiAnalysisScreen();
  });
}

if (extendYesBtn) {
  extendYesBtn.addEventListener('click', async () => {
    if (chatState.userRole === 'seller') {
      openExtendRequestDialog();
      return;
    }

    // 購入者側：バックエンド接続中なら保留中の延長申請を取得して同意画面を表示
    if (chatState.connectedBackend && chatState.chatCode && api) {
      try {
        const [extStatus, balRes] = await Promise.all([
          api.request(`/api/chats/${encodeURIComponent(chatState.chatCode)}/extension`),
          api.syncUserPoints(),
        ]);
        if (balRes && typeof balRes.balance === 'number') {
          chatState.buyerBalance = balRes.balance;
        }
        if (extStatus && extStatus.status === 'pending') {
          openExtendConsentDialog(extStatus);
          return;
        }
        showToast('出品側が延長時間を指定するのを待っています…（届くと自動で同意画面が開きます）');
        return;
      } catch (err) {
        showToast(err.message || '延長情報の取得に失敗しました');
        return;
      }
    }

    // デモモード（バックエンド未接続時）：まず同意オーバーレイを開いて体験可能に
    openExtendConsentDialog(chatState.pendingExtension || {
      extend_minutes: 10,
      extension_point: computeExtensionPoints(10),
    });
  });
}

// 出品側オーバーレイの操作
extendPresets.forEach((btn) => {
  btn.addEventListener('click', () => {
    updateExtendCalculator(btn.dataset.minutes);
  });
});

if (extendMinutesInput) {
  extendMinutesInput.addEventListener('input', () => {
    updateExtendCalculator(extendMinutesInput.value);
  });
}

if (closeExtendRequestBtn) {
  closeExtendRequestBtn.addEventListener('click', () => extendRequestDialog.close());
}
if (cancelExtendRequestBtn) {
  cancelExtendRequestBtn.addEventListener('click', () => extendRequestDialog.close());
}
if (extendRequestDialog) {
  extendRequestDialog.addEventListener('click', (event) => {
    if (event.target === extendRequestDialog) extendRequestDialog.close();
  });
}

if (submitExtendRequestBtn) {
  submitExtendRequestBtn.addEventListener('click', async () => {
    const mins = Math.max(1, Math.min(60, parseInt(extendMinutesInput.value, 10) || 10));
    const pts = computeExtensionPoints(mins);

    if (chatState.connectedBackend && chatState.chatCode && api) {
      submitExtendRequestBtn.disabled = true;
      try {
        const res = await api.request(
          `/api/chats/${encodeURIComponent(chatState.chatCode)}/extension/request`,
          {
            method: 'POST',
            body: { extend_minutes: mins },
          }
        );
        extendRequestDialog.close();
        showToast(`相手へ ${res.extend_minutes}分（${res.extension_point}pt）の延長申請を送りました。同意をお待ちください。`);
      } catch (err) {
        if (extendRequestErrorEl) {
          extendRequestErrorEl.textContent = err.message || '延長申請に失敗しました';
          extendRequestErrorEl.hidden = false;
        }
      } finally {
        submitExtendRequestBtn.disabled = false;
      }
      return;
    }

    // デモモード時は続けて相手側の同意オーバーレイも確認できる
    extendRequestDialog.close();
    showToast(`${mins}分（${pts}pt）の延長を申請しました（相手側の同意画面を表示します）`);
    openExtendConsentDialog({ extend_minutes: mins, extension_point: pts });
  });
}

// 購入者側同意オーバーレイの操作
if (closeExtendConsentBtn) {
  closeExtendConsentBtn.addEventListener('click', () => extendConsentDialog.close());
}
if (extendConsentDialog) {
  extendConsentDialog.addEventListener('click', (event) => {
    if (event.target === extendConsentDialog) extendConsentDialog.close();
  });
}

if (declineExtendBtn) {
  declineExtendBtn.addEventListener('click', async () => {
    if (chatState.connectedBackend && chatState.chatCode && api) {
      try {
        await api.request(
          `/api/chats/${encodeURIComponent(chatState.chatCode)}/extension/respond`,
          {
            method: 'POST',
            body: { approve: false },
          }
        );
      } catch (_err) {
        // 辞退エラーでもAI分析画面へ遷移
      }
    }
    extendConsentDialog.close();
    goToAiAnalysisScreen();
  });
}

if (approveExtendBtn) {
  approveExtendBtn.addEventListener('click', async () => {
    const info = chatState.pendingExtension || { extend_minutes: 10, extension_point: 100 };

    if (chatState.connectedBackend && chatState.chatCode && api) {
      approveExtendBtn.disabled = true;
      try {
        const res = await api.request(
          `/api/chats/${encodeURIComponent(chatState.chatCode)}/extension/respond`,
          {
            method: 'POST',
            body: { approve: true },
          }
        );
        if (typeof res.buyer_balance_after === 'number') {
          chatState.buyerBalance = res.buyer_balance_after;
          api.setCurrentUser({ user_point: res.buyer_balance_after });
        }
        const extKey = String(res.requested_at || res.total_duration_after || `${res.extend_minutes}-${Date.now()}`);
        applyExtensionMinutes(res.extend_minutes, extKey);
      } catch (err) {
        if (extendConsentErrorEl) {
          extendConsentErrorEl.textContent = err.message || '延長の承認に失敗しました';
          extendConsentErrorEl.hidden = false;
        }
      } finally {
        approveExtendBtn.disabled = false;
      }
      return;
    }

    // デモモード
    applyExtensionMinutes(info.extend_minutes);
  });
}

// ---------- チャット送信＆通話開始・終了のバックエンド連携 ----------
form.addEventListener('submit', (event) => {
  event.preventDefault();
  sendMessage();
});

input.addEventListener('input', resizeInput);
input.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    sendMessage();
  }
});

function updateCallButtonUi() {
  if (!callButton) return;
  const label = callButton.querySelector('span');
  if (chatState.activeCallId) {
    callButton.classList.add('is-calling');
    if (label) label.textContent = '通話を終了';
  } else {
    callButton.classList.remove('is-calling');
    if (label) label.textContent = '通話する';
  }
}

callButton.addEventListener('click', async () => {
  if (chatState.activeCallId) {
    if (chatState.connectedBackend && api) {
      try {
        await api.request(`/api/calls/${chatState.activeCallId}/end`, { method: 'POST' });
      } catch (_err) {
        // 既に終了済みの場合もUIを戻す
      }
    }
    chatState.activeCallId = null;
    updateCallButtonUi();
    showToast('通話を終了しました');
    return;
  }
  callDialog.showModal();
});

document.querySelector('#closeDialog').addEventListener('click', () => callDialog.close());
document.querySelector('#cancelCall').addEventListener('click', () => callDialog.close());
document.querySelector('#startCall').addEventListener('click', async () => {
  callDialog.close();
  if (chatState.connectedBackend && chatState.matchingId && api) {
    try {
      const res = await api.request('/api/calls/start', {
        method: 'POST',
        body: { matching_id: chatState.matchingId, communication_type: 1 },
      });
      chatState.activeCallId = res.call_id;
      updateCallButtonUi();
      showToast('音声通話を開始しました');
      return;
    } catch (err) {
      showToast(err.message || '通話の開始に失敗しました');
      return;
    }
  }
  chatState.activeCallId = 'demo-call';
  updateCallButtonUi();
  showToast('デモモードで音声通話を開始しました（終了時間になると延長確認が表示されます）');
});

callDialog.addEventListener('click', (event) => {
  if (event.target === callDialog) callDialog.close();
});

// ---------- WebSocket 接続（メッセージ＆延長通知のリアルタイム受信） ----------
function connectChatWebSocket(chatCode) {
  if (!api || !api.isLoggedIn() || !chatCode) return;
  const wsUrl = `${api.getWsBaseUrl()}/api/chats/ws/${encodeURIComponent(chatCode)}?token=${encodeURIComponent(api.getToken())}`;
  try {
    const ws = new WebSocket(wsUrl);
    chatState.ws = ws;

    ws.addEventListener('message', async (event) => {
      let data;
      try {
        data = JSON.parse(event.data);
      } catch (_err) {
        return;
      }

      if (data.type === 'chat_message') {
        const me = api.getCurrentUser();
        const isMine = Boolean(me && data.sender_code === me.user_code);
        appendMessageBubble({
          text: data.message,
          isMine,
          sentAt: data.sent_at,
          senderLabel: data.sender_nickname || '相手',
          messageCode: data.message_code,
        });
      } else if (data.type === 'extension_requested') {
        if (chatState.userRole === 'buyer') {
          const bal = await api.syncUserPoints();
          if (bal && typeof bal.balance === 'number') {
            chatState.buyerBalance = bal.balance;
          }
          openExtendConsentDialog(data);
        }
      } else if (data.type === 'extension_approved') {
        if (typeof data.buyer_balance_after === 'number' && chatState.userRole === 'buyer') {
          chatState.buyerBalance = data.buyer_balance_after;
          api.setCurrentUser({ user_point: data.buyer_balance_after });
        }
        const extKey = String(data.requested_at || data.total_duration_after || '');
        applyExtensionMinutes(data.extend_minutes, extKey);
      } else if (data.type === 'extension_declined') {
        showToast('延長が辞退されました。AI分析画面へ移動します。');
        window.setTimeout(() => goToAiAnalysisScreen(), 900);
      }
    });
  } catch (_err) {
    // WebSocket 接続不可環境では REST API のみで動作継続
  }
}

// ---------- 初期化：バックエンド接続＆タイマー開始＆ヤギまばたき ----------
async function initChatRoom() {
  // まずURLクエリ or data-minutes から初期タイマーを決定
  const querySeconds = parseInt(urlParams.get('seconds') || '', 10);
  const queryMinutes = parseInt(urlParams.get('minutes') || '', 10);
  const attrMinutes = parseInt(
    (notice && notice.dataset.minutes) || (minutesEl && minutesEl.textContent) || '5',
    10
  );
  const fallbackMinutes =
    Number.isFinite(queryMinutes) && queryMinutes > 0
      ? queryMinutes
      : Number.isFinite(attrMinutes) && attrMinutes > 0
        ? attrMinutes
        : 5;

  let initialSeconds =
    Number.isFinite(querySeconds) && querySeconds >= 0
      ? querySeconds
      : fallbackMinutes * 60;

  if (api && api.isLoggedIn()) {
    try {
      let room = null;
      if (chatState.chatCode) {
        room = await api.request(`/api/chats/${encodeURIComponent(chatState.chatCode)}`);
      } else if (chatState.matchingId) {
        room = await api.request('/api/chats', {
          method: 'POST',
          body: { matching_id: chatState.matchingId },
        });
      } else {
        const rooms = await api.request('/api/chats');
        if (Array.isArray(rooms) && rooms.length > 0) {
          room = rooms[0];
        }
      }

      if (room) {
        chatState.connectedBackend = true;
        chatState.chatCode = room.chat_code;
        chatState.matchingId = room.matching_id;
        chatState.userRole = urlParams.get('role') || room.user_role || 'buyer';
        chatState.desiredDuration = room.desired_duration || fallbackMinutes;
        chatState.letterPoint = room.point || 100;
        chatState.unitPointPerMin = Math.max(
          1,
          Math.round(chatState.letterPoint / Math.max(1, chatState.desiredDuration))
        );

        if (chatTitleEl && room.title) {
          chatTitleEl.textContent = room.title;
        }
        if (chatCategoryEl) {
          const partnerName =
            chatState.userRole === 'seller' ? room.buyer_nickname : room.seller_nickname;
          chatCategoryEl.textContent = `${partnerName}さんとのチャット`;
        }

        if (!Number.isFinite(querySeconds) && !Number.isFinite(queryMinutes)) {
          initialSeconds = chatState.desiredDuration * 60;
        }

        // 実DBのメッセージ履歴で表示を置き換え
        const history = await api.request(
          `/api/chats/${encodeURIComponent(room.chat_code)}/messages`
        );
        messageList.innerHTML = '<div class="day-label"><span>トーク履歴</span></div>';
        history.forEach((msg) => {
          appendMessageBubble({
            text: msg.message,
            isMine: Boolean(msg.is_mine),
            sentAt: msg.sent_at,
            senderLabel: msg.sender_nickname,
            messageCode: msg.message_code,
          });
        });

        // 残高・保留中延長申請・WebSocket を同期
        const [bal, ext] = await Promise.all([
          api.syncUserPoints(),
          api.request(`/api/chats/${encodeURIComponent(room.chat_code)}/extension`),
        ]);
        if (bal && typeof bal.balance === 'number') {
          chatState.buyerBalance = bal.balance;
        }
        if (ext && ext.status === 'pending' && chatState.userRole === 'buyer') {
          openExtendConsentDialog(ext);
        }

        connectChatWebSocket(room.chat_code);
      }
    } catch (_err) {
      // 未起動・対象ルームなしの場合は既存モック表示をそのまま維持
    }
  }

  startCountdown(initialSeconds);

  // たまにパチッとまばたきする演出
  if (goatImg) {
    const baseSrc = './images/chat-goat.png';
    const blinkSrc = './images/pointsgoat_blink.png';
    let blinkLoaded = false;
    const preImg = new Image();
    preImg.onload = () => {
      blinkLoaded = true;
    };
    preImg.src = blinkSrc;

    function scheduleBlink() {
      const waitMs = 2800 + Math.random() * 2600;
      window.setTimeout(() => {
        if (blinkLoaded) {
          goatImg.src = blinkSrc;
          window.setTimeout(() => {
            goatImg.src = baseSrc;
            scheduleBlink();
          }, 180);
        } else {
          scheduleBlink();
        }
      }, waitMs);
    }

    scheduleBlink();
  }
}

initChatRoom();
