import { defineConfig } from '@hey-api/openapi-ts';
import 'dotenv/config';

export default defineConfig({
	input: `${process.env.VITE_API_URL}/openapi.json`,
	output: 'src/lib/api/generated',
	plugins: [
		'@hey-api/client-fetch',
		'@hey-api/typescript',
		'@hey-api/sdk'
		// optiionally can add 'zod', if runtime validation at the API boundary is needed,
		// not just compile-time types. Off by default to keep generation minimal.
	]
});
