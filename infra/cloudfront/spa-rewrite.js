function handler(event) {
    var request = event.request;
    var uri = request.uri;

    // Never rewrite API, health, readiness, or static asset paths containing a file extension
    if (
        uri === '/health' ||
        uri === '/ready' ||
        uri === '/api' ||
        uri.indexOf('/api/') === 0 ||
        uri.indexOf('.') !== -1
    ) {
        return request;
    }

    request.uri = '/index.html';
    return request;
}
