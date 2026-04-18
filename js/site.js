$(document).ready(function () {
    const queryString = window.location.search;
    const urlParams = new URLSearchParams(queryString);
    const token = urlParams.get("token");

    $("#sendButton").click(function () {
        $.getJSON(`/get-data?token=${token}&command=${$('#commandInput').val()}`, function (data, status, xhr) {
            response = "result" in data ? data["result"] : JSON.stringify(data)
            if ($("#outputTextarea").val() == "") {
                $("#outputTextarea").val(response + "\n").change()
            }
            else {
                $("#outputTextarea").val($("#outputTextarea").val() + "\n" + response + "\n").change()
            }
        });
    });

    // Poll for real-time spot events
    setInterval(function () {
        $.getJSON('/get-spots', function (events) {
            if (events.length > 0) {
                var textarea = $("#outputTextarea");
                events.forEach(function (e) {
                    var line = "SPOT | Symbol: " + e.symbolId;
                    if (e.time) line += " | Time: " + e.time;
                    if (e.bid) line += " | BID: " + e.bid;
                    if (e.ask) line += " | ASK: " + e.ask;
                    textarea.val(textarea.val() + line + "\n");
                    if (e.trendbar) {
                        var tb = e.trendbar;
                        var ohlc = "  OHLC [" + tb.period + "] O: " + tb.open + " H: " + tb.high + " L: " + tb.low + " C: " + tb.close + " V: " + tb.volume;
                        textarea.val(textarea.val() + ohlc + "\n");
                    }
                });
                textarea.scrollTop(textarea[0].scrollHeight);
            }
        });
    }, 500);
});
