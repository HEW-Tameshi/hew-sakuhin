const api = window.KokoroApi || null;
const modal = document.getElementById("purchase-modal");
const modalTitle = document.getElementById("modal-title");
const modalPoint = document.getElementById("modal-point");
const modalPrice = document.getElementById("modal-price");
const currentPoint = document.getElementById("current-point");

const modalClose = document.getElementById("modal-close");
const cancelButton = document.getElementById("cancel-button");
const confirmButton = document.getElementById("confirm-button");
const subscriptionButton = document.getElementById("subscription-button");
const historyLink = document.querySelector(".history-link a");

let selectedPoint = 0;
let selectedPrice = 0;
let isSubscription = false;
let isCancelingSubscription = false;
let hasActiveSubscription = false;

function updateSubscriptionButtonUi() {
  if (!subscriptionButton) return;
  if (hasActiveSubscription) {
    subscriptionButton.textContent = "加入中（解約する）";
  } else {
    subscriptionButton.textContent = "月額 700円で購入";
  }
}

async function initPointPage() {
  if (!api || !api.isLoggedIn()) return;
  const balanceRes = await api.syncUserPoints();
  if (balanceRes) {
    hasActiveSubscription = Boolean(balanceRes.has_active_subscription);
    updateSubscriptionButtonUi();
  }
}

function openModal(point, price, subscription = false, cancelSub = false) {
  selectedPoint = point;
  selectedPrice = price;
  isSubscription = subscription;
  isCancelingSubscription = cancelSub;

  if (cancelSub) {
    modalTitle.textContent = "プレミアムプランを解約しますか？";
    modalPoint.textContent = "毎月の700pt付与を停止";
    modalPrice.textContent = "解約手数料 0円";
    confirmButton.textContent = "解約する";
  } else if (subscription) {
    modalTitle.textContent = "プレミアムプランに登録しますか？";
    modalPoint.textContent = "毎月 700pt";
    modalPrice.textContent = "月額 700円";
    confirmButton.textContent = "購入する";
  } else {
    modalTitle.textContent = "ポイントを購入しますか？";
    modalPoint.textContent = `${point.toLocaleString()}pt`;
    modalPrice.textContent = `${price.toLocaleString()}円`;
    confirmButton.textContent = "購入する";
  }

  modal.classList.add("is-open");
  modal.setAttribute("aria-hidden", "false");
}

function closeModal() {
  modal.classList.remove("is-open");
  modal.setAttribute("aria-hidden", "true");
}

document.querySelectorAll(".buy-button").forEach((button) => {
  button.addEventListener("click", () => {
    const point = Number(button.dataset.point);
    const price = Number(button.dataset.price);

    openModal(point, price, false, false);
  });
});

subscriptionButton.addEventListener("click", () => {
  if (hasActiveSubscription) {
    openModal(0, 0, true, true);
  } else {
    openModal(700, 700, true, false);
  }
});

if (historyLink) {
  historyLink.addEventListener("click", async (event) => {
    event.preventDefault();
    if (!api || !api.isLoggedIn()) {
      alert("ポイント履歴を確認するにはログインが必要です。");
      return;
    }
    try {
      const history = await api.request("/api/points/history");
      if (!Array.isArray(history) || history.length === 0) {
        alert("まだポイント履歴はありません。");
        return;
      }
      const lines = history.slice(0, 10).map((item) => {
        const sign = item.point >= 0 ? "+" : "";
        return `${api.formatDateTime(item.created_at)}  ${item.point_type_label}  ${sign}${item.point}pt`;
      });
      alert(`【直近のポイント履歴】\n\n${lines.join("\n")}`);
    } catch (err) {
      alert(err.message || "ポイント履歴の取得に失敗しました。");
    }
  });
}

modalClose.addEventListener("click", closeModal);
cancelButton.addEventListener("click", closeModal);

modal.addEventListener("click", (event) => {
  if (event.target === modal) {
    closeModal();
  }
});

confirmButton.addEventListener("click", async () => {
  if (api && api.isLoggedIn()) {
    confirmButton.disabled = true;
    try {
      if (isCancelingSubscription) {
        await api.request("/api/points/subscription", { method: "DELETE" });
        hasActiveSubscription = false;
        updateSubscriptionButtonUi();
        alert("プレミアムプランを解約しました。");
      } else if (isSubscription) {
        const sub = await api.request("/api/points/subscription", {
          method: "POST",
          body: { payment_method: 1 },
        });
        hasActiveSubscription = true;
        updateSubscriptionButtonUi();
        if (typeof sub.balance_after === "number") {
          api.setCurrentUser({ user_point: sub.balance_after });
          api.updatePointBadges(sub.balance_after);
        } else {
          await api.syncUserPoints();
        }
        alert(`プレミアムプランに登録しました。${sub.granted_points || 700}ptが付与されました。`);
      } else {
        const charged = await api.request("/api/points/charge", {
          method: "POST",
          body: { points: selectedPoint, payment_method: 1 },
        });
        if (typeof charged.balance_after === "number") {
          api.setCurrentUser({ user_point: charged.balance_after });
          api.updatePointBadges(charged.balance_after);
        }
        alert(`${charged.charged_points.toLocaleString()}ptを購入しました。`);
      }
      closeModal();
    } catch (err) {
      alert(err.message || "処理に失敗しました。");
    } finally {
      confirmButton.disabled = false;
    }
    return;
  }

  // 未ログイン時のデモ動作
  if (isSubscription) {
    alert("プレミアムプランに登録しました。毎月700ptが付与されます。");
  } else {
    const beforePoint = Number(currentPoint.textContent.replace(/[^0-9]/g, "")) || 0;
    const afterPoint = beforePoint + selectedPoint;

    currentPoint.textContent = `${afterPoint.toLocaleString()}pt`;
    alert(`${selectedPoint.toLocaleString()}ptを購入しました。`);
  }

  closeModal();
});

initPointPage();