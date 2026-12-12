$(document).ready(function () {
    const albums = $('#albums');
    const renderText = $.fn.dataTable.render.text();

    // Keep DataTables from detecting literal angle brackets as HTML.
    renderText.type = renderText.display;

    albums.on('click', '.play-button', function () {
        const encodedPath = encodeURIComponent(this.dataset.path);
        window.location.href = `/music/play/?path=${encodedPath}`;
    });

    $.getJSON('/static/json/albums.json', function (data) {
        albums.DataTable({
            data: data.albums,
            order: [[0, 'asc'], [2, 'desc']],
            columns: [
                { data: 'artist', render: renderText },
                { data: 'album', render: renderText },
                { data: 'year', render: renderText },
                { data: 'path', render: renderText, visible: false },
                {
                    data: 'path',
                    orderable: false,
                    searchable: false,
                    render: function (path, type) {
                        if (type !== 'display') {
                            return '';
                        }

                        const button = document.createElement('button');
                        button.type = 'button';
                        button.className = 'play-button';
                        button.dataset.path = path;
                        button.setAttribute('aria-label', 'Play Album');

                        const icon = document.createElement('img');
                        icon.src = '/static/icons/play_circle_37dp_007BFF_FILL0_wght700_GRAD0_opsz40.svg';
                        icon.alt = 'Play';
                        icon.width = 24;
                        icon.height = 24;
                        button.append(icon);
                        return button;
                    }
                }
            ]
        });
    }).fail(function () {
        console.error('Error fetching album data.');
    });
});
