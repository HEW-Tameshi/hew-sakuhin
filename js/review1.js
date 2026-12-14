$(function () {
    const summary =
        '・相談内容を最後まで丁寧に聞いていました\n' +
        '・相手の気持ちに共感する言葉が多く見られました\n' +
        '・落ち着いた雰囲気で会話を進めていました\n' +
        '・相手が安心して話せる対応ができていました';

    let count = 0;
    const timer = setInterval(function () {
        $('#summarytext').text(
            $('#summarytext').text() + summary.charAt(count)
        );
        count += 1;

        if (count >= summary.length) {
            clearInterval(timer);
        }
    }, 20);

    $('.star').on('click', function () {
        const selectedIndex = $(this).index();

        $('.star').text('☆').removeClass('active');
        $('.star').each(function (index) {
            if (index <= selectedIndex) {
                $(this).text('★').addClass('active');
            }
        });

        $('#ratingtext').text((selectedIndex + 1) + ' / 5');
    });

    $('.tipbutton').on('click', function () {
        $('.tipbutton').removeClass('active');
        $(this).addClass('active');
        $('#point').text($(this).attr('data-point'));
    });

    let pointAfterSending = 0;

    $('#sendbutton').on('click', function () {
        const tipPoint = Number($('#point').text());
        const currentPoint = Number(
            $('#userpoint').text().replace(/[^0-9]/g, '')
        );

        pointAfterSending = currentPoint - tipPoint;

        $('#confirmTipPoint').text(tipPoint);
        $('#sendBeforePoint').text(currentPoint + 'pt');
        $('#sendAfterPoint').text(pointAfterSending + 'pt');

        if (pointAfterSending < 0) {
            $('#sendAfterPoint').text('不足');
            $('#sendConfirmMessage').text(
                'ポイントが不足しています。チップを変更してください。'
            );
            $('#sendConfirmButton').prop('disabled', true);
        } else {
            $('#sendConfirmMessage').text(
                'レビューとチップを相手に送信します。'
            );
            $('#sendConfirmButton').prop('disabled', false);
        }

        $('#sendconfirmmodal').css('display', 'flex');
    });

    $('#sendCancelButton, #sendconfirmclose').on('click', function () {
        $('#sendconfirmmodal').hide();
    });

    $('#sendconfirmmodal').on('click', function (event) {
        if (event.target === this) {
            $('#sendconfirmmodal').hide();
        }
    });

    $('#sendConfirmButton').on('click', function () {
        if (pointAfterSending < 0) {
            return;
        }

        $('#userpoint').text(pointAfterSending + 'pt');
        window.location.href = 'review2.html';
    });

    $('#closebutton').on('click', function () {
        window.location.href = 'index.html';
    });
});
