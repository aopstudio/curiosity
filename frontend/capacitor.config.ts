import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
	appId: 'app.curiosity.learn',
	appName: 'Curiosity',
	webDir: 'mobile-build',
	// Never log the personal JSON passed to the system document picker.
	loggingBehavior: 'none',
	backgroundColor: '#f7fbff',
	plugins: {
		SystemBars: { insetsHandling:'native', initialViewportFitValueHint:'cover' }
	}
};
export default config;
