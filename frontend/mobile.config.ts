// Native projects are generated locally. Keep branding, privacy defaults and
// packaging here so "cap add" on another checkout produces the same app.
import { execFileSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { mkdir, readFile, readdir, rename, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { homedir } from 'node:os';
import { basename, join, resolve } from 'node:path';
import sharp from 'sharp';

const {version,androidVersionCode} = JSON.parse(await readFile('package.json','utf8'));
const background = '#f7fbff';
const logo = await readFile('static/sprout.svg');

async function brand(path:string, fraction:number, shape:'square'|'transparent'|'round'|'rounded'='square') {
	const {width,height} = await sharp(path).metadata();
	const side = Math.round(Math.max(width,height)*fraction);
	const mark = await sharp(logo,{density:Math.ceil(72*side/100)}).resize(side,side).png().toBuffer();
	const image = sharp({create:{width,height,channels:4,
		background:shape==='transparent' ? '#00000000' : background}}).composite([{input:mark,gravity:'centre'}]);
	const png = await image.png().toBuffer();
	if (shape==='round' || shape==='rounded') {
		const mask = '<svg xmlns="http://www.w3.org/2000/svg" width="'+width+'" height="'+height+'" viewBox="0 0 100 100">'+
			'<rect x="1" y="1" width="98" height="98" rx="'+(shape==='round'?49:23)+'"/></svg>';
		await writeFile(path,await sharp(png).composite([{input:Buffer.from(mask),blend:'dest-in'}]).png().toBuffer());
	} else {
		// iOS app icons must be RGB even when every alpha value is opaque.
		await writeFile(path,shape==='transparent' ? png : await sharp(png).removeAlpha().png().toBuffer());
	}
}

async function replace(path:string, pattern:RegExp, value:string) {
	const current = await readFile(path,'utf8');
	if (!pattern.test(current)) throw new Error('请核对 Capacitor 原生工程模板 ' + path);
	const next = current.replace(pattern,value);
	if (next !== current) await writeFile(path,next);
}

async function androidPrivacy(main:string) {
	const manifest = main+'/AndroidManifest.xml';
	const current = await readFile(manifest,'utf8');
	if (current.indexOf('android.permission.INTERNET') > current.indexOf('<application')) {
		await replace(manifest,/(\s*<application\b[\s\S]*?<\/application>)\s*(?:<!-- Permissions -->\s*)?(<uses-permission android:name="android.permission.INTERNET"\s*\/>)/,
			'\n\n    $2$1');
	}
	await replace(manifest,/android:allowBackup="(?:true|false)"(?:\s+android:fullBackupContent="false")?(?:\s+android:dataExtractionRules="@xml\/curiosity_extraction")?/,
		'android:allowBackup="false"\n        android:fullBackupContent="false"\n        android:dataExtractionRules="@xml/curiosity_extraction"');
	// Android 12+ can treat device transfers separately from cloud backups.
	// Keep this WebView's storage private. The user's JSON lives outside it.
	const domains = ['root','file','database','sharedpref','external','device_root','device_file','device_database','device_sharedpref'];
	const excludes = domains.map(d=>'        <exclude domain="'+d+'" path="." />').join('\n');
	const sections = ['cloud-backup','device-transfer'].map(tag=>'    <'+tag+'>\n'+excludes+'\n    </'+tag+'>');
	await writeFile(main+'/res/xml/curiosity_extraction.xml',
		'<?xml version="1.0" encoding="utf-8"?>\n<data-extraction-rules>\n'+sections.join('\n')+'\n</data-extraction-rules>\n');
}

async function android() {
	const main = 'android/app/src/main';
	const res = main+'/res';
	await androidPrivacy(main);
	await replace('android/app/build.gradle',/versionName "[^"]+"/,'versionName "'+version+'"');
	if (!Number.isSafeInteger(androidVersionCode) || androidVersionCode < 1) throw new Error('请设置正确的 Android 版本号。');
	await replace('android/app/build.gradle',/versionCode \d+/,'versionCode '+androidVersionCode);
	await replace(res+'/values/ic_launcher_background.xml',/#[\dA-Fa-f]{6}/,background);
	// A one-colour version of static/sprout.svg. The face is a cutout so the
	// launcher can tint the whole mark without losing its eyes and smile.
	await writeFile(res+'/drawable/curiosity_monochrome.xml',[
		'<?xml version="1.0" encoding="utf-8"?>',
		'<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="108dp" android:height="108dp" android:viewportWidth="108" android:viewportHeight="108">',
		'    <group android:translateX="25" android:translateY="25" android:scaleX="0.58" android:scaleY="0.58">',
		'        <path android:fillColor="#FFFFFFFF" android:fillType="evenOdd" android:pathData="M38,24 Q20,22 20,5 Q42,4 48,20 Q52,0 80,2 Q79,19 62,24 Q94,24 94,55 L94,64 Q94,97 61,97 L39,97 Q6,97 6,64 L6,57 Q6,24 38,24 Z M50,43 C15,12 5,88 50,77 C95,88 85,12 50,43 Z"/>',
		'        <path android:fillColor="#FFFFFFFF" android:pathData="M30,55 a6,9 0,1 0,12 0 a6,9 0,1 0,-12 0 Z M59,55 a6,9 0,1 0,12 0 a6,9 0,1 0,-12 0 Z"/>',
		'        <path android:strokeColor="#FFFFFFFF" android:strokeWidth="4" android:strokeLineCap="round" android:pathData="M44,65 Q50,75 56,65"/>',
		'    </group>','</vector>',''
	].join('\n'));
	for (const name of ['ic_launcher','ic_launcher_round']) {
		await replace(res+'/mipmap-anydpi-v26/'+name+'.xml',/(\s*<monochrome android:drawable="@drawable\/curiosity_monochrome"\s*\/>)?\s*<\/adaptive-icon>/,
			'\n    <monochrome android:drawable="@drawable/curiosity_monochrome"/>\n</adaptive-icon>');
	}
	for (const folder of await readdir(res)) {
		const base = join(res,folder);
		if (folder.startsWith('drawable') && existsSync(join(base,'splash.png')))
			await brand(join(base,'splash.png'),0.17);
		if (!folder.startsWith('mipmap-') || !existsSync(join(base,'ic_launcher.png'))) continue;
		await brand(join(base,'ic_launcher.png'),0.78,'rounded');
		await brand(join(base,'ic_launcher_round.png'),0.73,'round');
		await brand(join(base,'ic_launcher_foreground.png'),0.58,'transparent');
	}
}

async function ios() {
	const assets = 'ios/App/App/Assets.xcassets/';
	await brand(assets+'AppIcon.appiconset/AppIcon-512@2x.png',0.77);
	const splash = assets+'Splash.imageset/';
	for (const name of await readdir(splash)) if (name.endsWith('.png')) await brand(splash+name,0.14);
}

async function apk() {
	const sdk = process.env.ANDROID_HOME || process.env.ANDROID_SDK_ROOT ||
		join(homedir(),process.platform === 'darwin' ? 'Library/Android/sdk' : 'Android/Sdk');
	const tools = join(sdk,'build-tools','35.0.0');
	const keys = process.env.CURIOSITY_SIGNING_DIR || join(homedir(),'.android','curiosity-local');
	const store = join(keys,'signing.p12');
	const password = join(keys,'store.pass');
	if (!existsSync(store) || !existsSync(password))
		throw new Error('未找到本机签名文件。请设置 CURIOSITY_SIGNING_DIR，或使用 npm run apk:debug 测试。');
	const exec = (cmd:string,args:string[]) => execFileSync(cmd,args,{
		stdio:'inherit',env:{...process.env,ANDROID_HOME:sdk}
	});
	exec('android/gradlew',['-p','android',':app:assembleRelease','--max-workers=3']);
	const build = 'android/app/build/outputs/apk/release';
	const aligned = build+'/curiosity-aligned.apk';
	const out = resolve('../dist/Curiosity-'+version+'.apk');
	const candidate = out+'.tmp';
	await mkdir('../dist',{recursive:true});
	exec(join(tools,'zipalign'),['-f','-P','16','4',build+'/app-release-unsigned.apk',aligned]);
	exec(join(tools,'apksigner'),['sign','--ks',store,'--ks-pass','file:'+password,'--ks-key-alias','curiosity',
		'--v4-signing-enabled','false','--out',candidate,aligned]);
	exec(join(tools,'zipalign'),['-c','-P','16','4',candidate]);
	exec(join(tools,'apksigner'),['verify','--verbose','--print-certs',candidate]);
	const digest = createHash('sha256').update(await readFile(candidate)).digest('hex');
	await rename(candidate,out);
	await writeFile(out+'.sha256',digest+'  '+basename(out)+'\n');
	console.log('APK',out);
}

switch (process.argv[2]) {
	case 'android': await android(); break;
	case 'ios': await ios(); break;
	case 'apk': await apk(); break;
	default: throw new Error('Expected android, ios or apk.');
}
