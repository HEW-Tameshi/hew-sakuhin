
// 出品履歴の絞り込み・集計・詳細ダイアログ

document.addEventListener("DOMContentLoaded", () => {
  const cards = [...document.querySelectorAll(".listing-card")];
  const filterButtons = [...document.querySelectorAll(".filter-button")];

  const listingCount = document.getElementById("listingCount");
  const soldCount = document.getElementById("soldCount");
  const earnedPoints = document.getElementById("earnedPoints");
  const resultCount = document.getElementById("resultCount");
  const emptyMessage = document.getElementById("emptyMessage");

  const dialog = document.getElementById("detailDialog");
  const dialogTitle = document.getElementById("dialogTitle");
  const dialogDescription = document.getElementById("dialogDescription");
  const dialogCategory = document.getElementById("dialogCategory");
  const dialogDate = document.getElementById("dialogDate");
  const dialogPoints = document.getElementById("dialogPoints");
  const dialogStatus = document.getElementById("dialogStatus");

  // 出品数・販売完了数・獲得ポイントを集計
  const soldCards = cards.filter(card => card.dataset.status === "done");

  const totalEarnedPoints = soldCards.reduce((total, card) => {
    return total + Number(card.dataset.points);
  }, 0);

  listingCount.textContent = cards.length;
  soldCount.textContent = soldCards.length;
  earnedPoints.textContent = totalEarnedPoints;

  // ステータスで出品履歴を絞り込む
  filterButtons.forEach(button => {
    button.addEventListener("click", () => {
      const selectedFilter = button.dataset.filter;
      let visibleCount = 0;

      filterButtons.forEach(item => {
        const isActive = item === button;

        item.classList.toggle("active", isActive);
        item.setAttribute("aria-pressed", String(isActive));
      });

      cards.forEach(card => {
        const isVisible =
          selectedFilter === "all" ||
          card.dataset.status === selectedFilter;

        card.hidden = !isVisible;

        if (isVisible) {
          visibleCount++;
        }
      });

      resultCount.textContent = `全 ${visibleCount} 件`;
      emptyMessage.hidden = visibleCount !== 0;
    });
  });

  // 出品内容の詳細を表示
  cards.forEach(card => {
    const detailButton = card.querySelector(".detail-button");

    detailButton.addEventListener("click", () => {
      dialogTitle.textContent = card.dataset.title;
      dialogDescription.textContent = card.dataset.description;
      dialogCategory.textContent = card.dataset.category;
      dialogDate.textContent = card.dataset.date;
      dialogPoints.textContent = `${card.dataset.points} pt`;
      dialogStatus.textContent = card.dataset.statusLabel;

      dialog.showModal();
    });
  });

  // ダイアログを閉じる
  document.getElementById("dialogClose").addEventListener("click", () => {
    dialog.close();
  });

  document.getElementById("dialogCloseBottom").addEventListener("click", () => {
    dialog.close();
  });

  // ダイアログの外側をクリックしても閉じる
  dialog.addEventListener("click", event => {
    if (event.target === dialog) {
      dialog.close();
    }
  });
});
