$(document).ready(function () {
    $.getJSON('/static/json/albums.json', function (data) {
        const text = $.fn.dataTable.render.text();

        $('#albums').DataTable({
            data: data.albums,
            order: [[0, "asc"], [2, "desc"]],
            columns: [
                { title: "Artist", data: "artist", render: text },
                { title: "Album", data: "album", render: text },
                { title: "Year", data: "year", render: text },
                { title: "Path", data: "path", visible: false, render: text },
                {
                    title: "",
                    data: null,
                    orderable: false,
                    searchable: false,
                    defaultContent: `<button class="play-button" aria-label="Play Album">
                        <img src="/static/icons/play_circle_37dp_007BFF_FILL0_wght700_GRAD0_opsz40.svg" alt="Play" width="24" height="24">
                    </button>`
                }
            ]
        });

        $('#albums').on('click', '.play-button', function () {
            const album = $('#albums').DataTable().row(this.closest('tr')).data();
            // Catalogs produced on Windows before this change may use native separators.
            const path = album.path.replace(/\\/g, '/');
            window.location.href = `/music/play/?path=${encodeURIComponent(path)}`;
        });
    }).fail(function () {
        console.error('Error fetching album data.');
    });
});
