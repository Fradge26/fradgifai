const root = document.querySelector(".pdf-viewer");
const container = root.querySelector(".pdf-scroll");
const toolbar = root.querySelector(".pdf-toolbar");
const pageNumber = document.querySelector("#pdf-page-number");
const pageCount = document.querySelector("#pdf-page-count");
const previous = document.querySelector("#pdf-previous");
const next = document.querySelector("#pdf-next");
const status = document.querySelector("#pdf-status");

async function openPdf() {
    const assets = new URL(root.dataset.pdfjsRoot, location.origin);
    const asset = (path) => new URL(path, assets).href;
    const pdfjs = await import(asset("build/pdf.mjs"));
    const { EventBus, PDFLinkService, PDFViewer } = await import(asset("web/pdf_viewer.mjs"));

    pdfjs.GlobalWorkerOptions.workerSrc = asset("build/pdf.worker.mjs");

    const eventBus = new EventBus();
    const linkService = new PDFLinkService({ eventBus });
    linkService.externalLinkEnabled = false;
    const viewer = new PDFViewer({
        container,
        eventBus,
        linkService,
        annotationMode: pdfjs.AnnotationMode.DISABLE,
        annotationEditorMode: pdfjs.AnnotationEditorType.DISABLE,
        enableAutoLinking: false,
    });
    linkService.setViewer(viewer);

    function updatePageControls() {
        pageNumber.value = viewer.currentPageNumber;
        previous.disabled = viewer.currentPageNumber <= 1;
        next.disabled = viewer.currentPageNumber >= viewer.pagesCount;
    }

    eventBus.on("pagesinit", () => {
        viewer.currentScaleValue = "page-width";
        pageNumber.max = viewer.pagesCount;
        pageCount.textContent = `/ ${viewer.pagesCount}`;
        updatePageControls();
        toolbar.disabled = false;
        status.textContent = "";
    });
    eventBus.on("pagechanging", updatePageControls);
    eventBus.on("pagerendered", ({ error }) => {
        if (error) {
            status.textContent = "A page could not be rendered.";
        }
    });

    previous.addEventListener("click", () => viewer.previousPage());
    next.addEventListener("click", () => viewer.nextPage());
    pageNumber.addEventListener("change", () => {
        const requestedPage = pageNumber.valueAsNumber;
        if (Number.isInteger(requestedPage) && requestedPage >= 1 && requestedPage <= viewer.pagesCount) {
            viewer.currentPageNumber = requestedPage;
        }
        updatePageControls();
    });
    document.querySelector("#pdf-zoom-out").addEventListener("click", () => viewer.decreaseScale());
    document.querySelector("#pdf-zoom-in").addEventListener("click", () => viewer.increaseScale());
    document.querySelector("#pdf-fit-width").addEventListener("click", () => {
        viewer.currentScaleValue = "page-width";
    });

    function fitCurrentPage() {
        const currentPage = viewer.currentPageNumber;
        viewer.currentScaleValue = "page-fit";
        viewer.currentPageNumber = currentPage;
    }

    document.querySelector("#pdf-fit-page").addEventListener("click", fitCurrentPage);
    new ResizeObserver(() => {
        if (container.clientWidth <= 0 || container.clientHeight <= 0) {
            return;
        }
        if (viewer.currentScaleValue === "page-fit") {
            fitCurrentPage();
        } else if (viewer.currentScaleValue === "page-width") {
            viewer.currentScaleValue = "page-width";
        }
    }).observe(container);

    const pdf = await pdfjs.getDocument({
        url: root.dataset.pdfUrl,
        cMapUrl: asset("cmaps/"),
        standardFontDataUrl: asset("standard_fonts/"),
        wasmUrl: asset("wasm/"),
        useWasm: false,
        isEvalSupported: false,
    }).promise;
    await pdf.getPage(1);
    linkService.setDocument(pdf);
    viewer.setDocument(pdf);
}

status.textContent = "Loading PDF…";
openPdf().catch(() => {
    toolbar.disabled = true;
    status.textContent = "Unable to open this PDF.";
});
