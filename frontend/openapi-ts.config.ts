import { defineConfig } from '@hey-api/openapi-ts';

export default defineConfig({
	// reads from the committed schema file at the repo root.
	input: '../openapi.json',
	output: 'src/lib/api/generated',
	plugins: [
		'@hey-api/client-fetch',
		'@hey-api/typescript',
		'@hey-api/sdk'
		// optionally may add 'zod' for runtime validation at the API boundary
		// not just compile-time types. Off by default to keep generation minimal.
	]
});
