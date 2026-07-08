import { client } from './generated/client.gen';

// hey-api's client-fetch is a singleton, configure once, every generated
// SDK function reuses it. This file is the one place that knows about
// base URL, cookie credentials, and error behavior.
client.setConfig({
	baseUrl: import.meta.env.VITE_API_URL ?? 'http://localhost/v1',
	credentials: 'include',
	throwOnError: true // generated calls throw on non-2xx instead of returning {data, error}
});

export { client };
