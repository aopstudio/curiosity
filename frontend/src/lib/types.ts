export interface UserPublic {
	id: string;
	email: string | null;
	display_name: string;
	is_guest: boolean;
	created_at: string;
	last_seen_at: string;
	stats?: { bookmarks: number; read: number };
}

export interface DomainInfo {
	id: string;
	name: string;
	name_en: string;
	description: string;
	color: string;
	glyph: string;
	article_count?: number;
}

export interface Taxonomy {
	category_labels: Record<string, string[]>;
	domains: DomainInfo[];
	entity_types: Record<string, { name: string; shape: string }>;
	relation_sources: Record<string, string>;
	kinds: Record<string, string>;
	total_articles: number;
}

export interface ArticleCompact {
	id: string;
	title: string;
	title_en: string | null;
	description: string;
	summary: string;
	domain: string;
	domain_name: string;
	domain_color: string;
	entity_type: string;
	entity_type_name: string;
	image_url: string | null;
	tags: string[];
	quality: number;
	featured: boolean;
	bookmarked: boolean;
	read: boolean;
}

export interface RelatedItem {
	article: ArticleCompact;
	type: string;
	source: string;
	source_label: string;
	confidence: number;
	note: string | null;
	direction: 'in' | 'out';
}

export interface Attribute {
	label: string;
	value: string;
}

export interface Section {
	heading: string;
	body: string;
}

export interface ReadingState {
	first_seen_at: string;
	last_seen_at: string;
	view_count: number;
	seconds_spent: number;
	completed: boolean;
}

export interface ArticleDetail {
	id: string;
	wikidata_id: string | null;
	title: string;
	title_en: string | null;
	description: string;
	summary: string;
	image_url: string | null;
	source_url: string | null;
	source_name: string;
	language: string;
	domain: string;
	domain_info: DomainInfo;
	categories: string[];
	tags: string[];
	entity_type: string;
	entity_type_name: string;
	attributes: Attribute[];
	sections: Section[];
	quality: number;
	quality_status: string;
	featured: boolean;
	license_metadata: Record<string, string>;
	last_updated: string;
	bookmarked: boolean;
	reading: ReadingState | null;
	relations: RelatedItem[];
}

export interface Visit {
	pageid: number;
	qid: string | null;
	from_pageid: number | null;
	source: import('./trail.svelte').Source;
	event_type: 'open' | 'read';
	timestamp: string;
}

export interface Preferences {
	history_enabled: boolean;
	history_version: number;
	retain_daily: boolean;
	daily_count: number;
	interest_ratio: number;
	cross_domain_ratio: number;
	random_ratio: number;
	seed_domains: string[];
	excluded_domains: string[];
	manual_weights: Record<string, number>;
	theme: 'auto' | 'light' | 'dark';
	daily_reminder: boolean;
	reminder_time: string;
	weekly_digest: boolean;
	updated_at: string;
}

export interface ProfileDomain {
	domain: string;
	name: string;
	name_en: string;
	color: string;
	weight: number;
	share: number;
	event_count: number;
	manual: number;
	is_seed: boolean;
	excluded: boolean;
}

export interface ProfilePayload {
	profile: ProfileDomain[];
	seed_domains: string[];
	excluded_domains: string[];
	manual_weights: Record<string, number>;
	cold_start: boolean;
}

export interface DailyItem {
	article: ArticleCompact;
	kind: string;
	kind_label: string;
	reason: string;
	score: number;
	rank: number;
	feedback: string | null;
	date: string;
	generated_at: string;
}

export interface DailyPayload {
	date: string;
	items: DailyItem[];
	generated_at: string | null;
	cold_start: boolean;
	preferences: {
		daily_count: number;
		interest_ratio: number;
		cross_domain_ratio: number;
		random_ratio: number;
		seed_domains: string[];
	};
}

export interface GraphNode {
	id: string;
	title: string;
	domain: string;
	domain_name: string;
	domain_color: string;
	entity_type: string;
	entity_type_name: string;
	is_center?: boolean;
	bookmarked?: boolean;
	read?: boolean;
	visits?: number;
}

export interface GraphEdge {
	id?: string;
	source: string;
	target: string;
	type: string;
	source_kind?: string;
	source_or?: string;
	confidence?: number;
	note?: string | null;
}

export interface GraphPayload {
	center: string;
	nodes: GraphNode[];
	edges: GraphEdge[];
	depth: number;
}


export interface InterestOrigin {
	pageid: number;
	qid: string | null;
	title?: string;
	domain: string | null;
	category: string | null;
	signal: 'saved' | 'favorite' | 'open' | 'read';
	source?: Visit['source'];
	base: number;
	weight: number;
	excluded: boolean;
	reduced: boolean;
}

export interface DirectoryProfile extends ProfilePayload {
	profile: (ProfileDomain & { topic_weight: number })[];
	origins: InterestOrigin[];
	unclassified_share: number;
	rules: Record<string, 'hide' | 'reduce' | 'exclude'>;
}
