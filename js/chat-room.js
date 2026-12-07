const form = document.querySelector('#messageForm');
const input = document.querySelector('#messageInput');
const messageList = document.querySelector('#messageList');
const callDialog = document.querySelector('#callDialog');
const toast = document.querySelector('#toast');

function currentTime() {
  return new Intl.DateTimeFormat('ja-JP', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(new Date());
}

function resizeInput() {
  input.style.height = 'auto';
  input.style.height = `${Math.min(input.scrollHeight, 116)}px`;
}

function showToast(message) {
  toast.textContent = message;
  toast.classList.add('is-visible');
  window.clearTimeout(showToast.timer);
  showToast.timer = window.setTimeout(() => toast.classList.remove('is-visible'), 2600);
}

function sendMessage() {
  const text = input.value.trim();
  if (!text) return;

  const row = document.createElement('article');
  row.className = 'message-row message-row--me';

  const content = document.createElement('div');
  const bubble = document.createElement('div');
  const time = document.createElement('time');

  bubble.className = 'bubble bubble--me';
  bubble.textContent = text;
  time.textContent = currentTime();

  content.append(bubble, time);
  row.append(content);
  messageList.append(row);

  input.value = '';
  resizeInput();
  messageList.scrollTo({ top: messageList.scrollHeight, behavior: 'smooth' });
  input.focus();
}

// form.addEventListener('submit', (event) => {
//   event.preventDefault();
//   sendMessage();
// });

form.addEventListener('submit', (event) => {
  event.preventDefault();
  window.location.href = 'review1.html';
});

input.addEventListener('input', resizeInput);
input.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    sendMessage();
  }
});

document.querySelector('#callButton').addEventListener('click', () => callDialog.showModal());
document.querySelector('#closeDialog').addEventListener('click', () => callDialog.close());
document.querySelector('#cancelCall').addEventListener('click', () => callDialog.close());
document.querySelector('#startCall').addEventListener('click', () => {
  callDialog.close();
  showToast('モックアップのため、通話には接続されません');
});

callDialog.addEventListener('click', (event) => {
  if (event.target === callDialog) callDialog.close();
});

// チャット画面のヤギ：残り時間のカウントダウン表示＆まばたきアニメ
(function initChatGoatTimer() {
  const notice = document.querySelector('#chatGoatNotice');
  const goatImg = document.querySelector('#chatGoatImg');
  const messageEl = document.querySelector('#chatGoatMessage');
  const minutesEl = document.querySelector('#remainingMinutes');
  if (!notice || !messageEl || !minutesEl) return;

  // URLパラメータ ?minutes=15 があれば優先、無ければ data-minutes（既定5分）
  const params = new URLSearchParams(window.location.search);
  const queryMinutes = parseInt(params.get('minutes') || '', 10);
  const attrMinutes = parseInt(notice.dataset.minutes || minutesEl.textContent || '5', 10);
  const initialMinutes =
    Number.isFinite(queryMinutes) && queryMinutes > 0
      ? queryMinutes
      : Number.isFinite(attrMinutes) && attrMinutes > 0
        ? attrMinutes
        : 5;

  let remainingSeconds = initialMinutes * 60;

  function renderRemaining() {
    if (remainingSeconds <= 0) {
      notice.classList.add('is-ending');
      messageEl.textContent = '終了時間です';
      return;
    }

    const minutesLeft = Math.ceil(remainingSeconds / 60);
    minutesEl.textContent = String(minutesLeft);
    notice.classList.toggle('is-ending', minutesLeft <= 1);
  }

  renderRemaining();

  const countdownId = window.setInterval(() => {
    remainingSeconds = Math.max(0, remainingSeconds - 1);
    renderRemaining();
    if (remainingSeconds === 0) {
      window.clearInterval(countdownId);
      showToast('お時間になりました。お疲れさまでした！');
    }
  }, 1000);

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
})();
