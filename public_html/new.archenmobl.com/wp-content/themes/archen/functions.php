<?php
/**
 * Archen – lightweight theme for Elementor + WooCommerce.
 * Layout and design live in Elementor (Theme Builder); this theme only provides
 * a clean canvas, the brand fonts and the brand tokens.
 */
defined( 'ABSPATH' ) || exit;

const ARCHEN_VER = '0.1.0';

add_action( 'after_setup_theme', function () {
	load_theme_textdomain( 'archen', get_template_directory() . '/languages' );
	add_theme_support( 'title-tag' );
	add_theme_support( 'post-thumbnails' );
	add_theme_support( 'custom-logo', [ 'height' => 80, 'width' => 240, 'flex-height' => true, 'flex-width' => true ] );
	add_theme_support( 'html5', [ 'search-form', 'gallery', 'caption', 'style', 'script', 'navigation-widgets' ] );
	add_theme_support( 'responsive-embeds' );
	add_theme_support( 'woocommerce' );
	add_theme_support( 'wc-product-gallery-zoom' );
	add_theme_support( 'wc-product-gallery-lightbox' );
	add_theme_support( 'wc-product-gallery-slider' );
	register_nav_menus( [
		'primary' => __( 'منوی اصلی', 'archen' ),
		'footer'  => __( 'منوی فوتر', 'archen' ),
	] );
} );

/* Elementor: let Theme Builder own header, footer, single and archive. */
add_action( 'elementor/theme/register_locations', function ( $manager ) {
	$manager->register_all_core_location();
} );

/* Brand fonts (local Vazirmatn FD) and base tokens. */
add_action( 'wp_enqueue_scripts', function () {
	wp_enqueue_style( 'archen', get_stylesheet_uri(), [], ARCHEN_VER );
	wp_enqueue_style( 'archen-base', get_template_directory_uri() . '/assets/base.css', [ 'archen' ], ARCHEN_VER );
} );
add_action( 'elementor/editor/after_enqueue_styles', function () {
	wp_enqueue_style( 'archen-fonts', get_template_directory_uri() . '/assets/fonts.css', [], ARCHEN_VER );
} );

/* Preload the two most used weights. */
add_action( 'wp_head', function () {
	$base = get_template_directory_uri() . '/assets/fonts/';
	foreach ( [ 'Vazirmatn-FD-Regular', 'Vazirmatn-FD-ExtraBold' ] as $f ) {
		printf( '<link rel="preload" href="%s" as="font" type="font/woff2" crossorigin>' . "\n", esc_url( $base . $f . '.woff2' ) );
	}
}, 1 );

/* Make the local font selectable in Elementor's typography controls. */
add_filter( 'elementor/fonts/additional_fonts', function ( $fonts ) {
	$fonts['Vazirmatn'] = 'system';
	return $fonts;
} );

/* No Google Fonts, no Font Awesome on the front end. */
add_filter( 'elementor/frontend/print_google_fonts', '__return_false' );
add_action( 'wp_enqueue_scripts', function () {
	foreach ( [ 'font-awesome', 'elementor-icons-fa-solid', 'elementor-icons-fa-regular', 'elementor-icons-fa-brands' ] as $h ) {
		wp_dequeue_style( $h );
	}
}, 20 );


/* Staging guard: keep the site out of search results while it lives on new.* */
add_action( 'send_headers', function () {
	if ( str_starts_with( (string) wp_parse_url( home_url(), PHP_URL_HOST ), 'new.' ) ) {
		header( 'X-Robots-Tag: noindex, nofollow', true );
	}
} );

/* Scroll reveal for elements with the .rv class. */
add_action( 'wp_enqueue_scripts', function () {
	wp_enqueue_script( 'archen-reveal', get_template_directory_uri() . '/assets/reveal.js', [], ARCHEN_VER, [ 'strategy' => 'defer', 'in_footer' => false ] );
} );
