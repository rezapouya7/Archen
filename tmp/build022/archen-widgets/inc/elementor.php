<?php
/**
 * Elementor integration: category, assets, widgets, helpers, settings.
 */
defined( 'ABSPATH' ) || exit;

/* ---------- helpers ---------- */
function aw_wa_number(): string {
	return preg_replace( '/\D/', '', (string) get_option( 'archen_whatsapp', '989128636725' ) );
}
function aw_wa( string $msg ): string {
	return 'https://wa.me/' . aw_wa_number() . '?text=' . rawurlencode( $msg );
}
/** Allow <em>, <b>, <br> in headings typed in Elementor. */
function aw_kses( string $s ): string {
	return wp_kses( $s, [ 'em' => [], 'b' => [], 'strong' => [], 'br' => [], 'span' => [ 'class' => [] ] ] );
}
function aw_img( $media, string $alt = '', string $attrs = '' ): string {
	$url = is_array( $media ) ? ( $media['url'] ?? '' ) : '';
	if ( ! $url ) {
		return '';
	}
	return sprintf( '<img src="%s" alt="%s" %s>', esc_url( $url ), esc_attr( $alt ), $attrs );
}
function aw_link_attrs( $link ): string {
	if ( ! is_array( $link ) || empty( $link['url'] ) ) {
		return 'href="#"';
	}
	$a = 'href="' . esc_url( $link['url'] ) . '"';
	if ( ! empty( $link['is_external'] ) ) {
		$a .= ' target="_blank"';
	}
	if ( ! empty( $link['nofollow'] ) || ! empty( $link['is_external'] ) ) {
		$a .= ' rel="noopener' . ( ! empty( $link['nofollow'] ) ? ' nofollow' : '' ) . '"';
	}
	return $a;
}
/** Swatch CSS background for a term (image, then colour). */
function aw_term_bg( $term_id ): string {
	$img = (int) get_term_meta( $term_id, 'archen_swatch_image', true );
	if ( $img ) {
		$u = wp_get_attachment_image_url( $img, 'thumbnail' );
		if ( $u ) {
			return 'url(' . esc_url( $u ) . ') center/cover';
		}
	}
	$c = (string) get_term_meta( $term_id, 'archen_swatch_color', true );
	return $c ? esc_attr( $c ) : '#e5ebf0';
}

/* ---------- settings: WhatsApp number ---------- */
add_action( 'admin_init', function () {
	register_setting( 'general', 'archen_whatsapp', [ 'type' => 'string', 'sanitize_callback' => fn( $v ) => preg_replace( '/\D/', '', (string) $v ), 'default' => '989128636725' ] );
	add_settings_field( 'archen_whatsapp', 'شماره‌ی واتساپ آرچن', function () {
		printf( '<input name="archen_whatsapp" type="text" dir="ltr" class="regular-text" value="%s"><p class="description">با کد کشور و بدون صفر و +؛ مثل 989128636725. همه‌ی دکمه‌های واتساپ سایت از این شماره استفاده می‌کنند.</p>', esc_attr( get_option( 'archen_whatsapp', '989128636725' ) ) );
	}, 'general' );
} );

/* ---------- assets ---------- */
add_action( 'wp_enqueue_scripts', 'aw_register_assets', 5 );
add_action( 'elementor/frontend/after_register_scripts', 'aw_register_assets' );
add_action( 'elementor/frontend/after_register_styles', 'aw_register_assets' );
function aw_register_assets() {
	if ( wp_style_is( 'aw-front', 'registered' ) ) {
		return;
	}
	wp_register_style( 'aw-front', ARCHEN_W_URL . 'assets/aw-front.css', [], ARCHEN_W_VER . '.' . filemtime( ARCHEN_W_DIR . 'assets/aw-front.css' ) );
	wp_register_script( 'aw-front', ARCHEN_W_URL . 'assets/aw-front.js', [ 'jquery' ], ARCHEN_W_VER . '.' . filemtime( ARCHEN_W_DIR . 'assets/aw-front.js' ), true );
	wp_localize_script( 'aw-front', 'awFront', [
		'ajax'  => admin_url( 'admin-ajax.php' ),
		'nonce' => wp_create_nonce( 'aw_dealer' ),
		'wa'    => aw_wa_number(),
	] );
}
/* Product template uses native Woo widgets styled by aw-front.css */
add_action( 'wp_enqueue_scripts', function () {
	if ( function_exists( 'is_product' ) && is_product() ) {
		wp_enqueue_style( 'aw-front' );
	}
}, 20 );

/* ---------- cart count fragment ---------- */
add_filter( 'woocommerce_add_to_cart_fragments', function ( $f ) {
	$n = WC()->cart ? WC()->cart->get_cart_contents_count() : 0;
	$f['span.aw-cnt'] = '<span class="cnt num aw-cnt">' . ( $n ? esc_html( number_format_i18n( $n ) ) : '' ) . '</span>';
	return $f;
} );

/* ---------- dealer form (AJAX) ---------- */
add_action( 'wp_ajax_aw_dealer', 'aw_dealer_submit' );
add_action( 'wp_ajax_nopriv_aw_dealer', 'aw_dealer_submit' );
function aw_dealer_submit() {
	check_ajax_referer( 'aw_dealer', 'nonce' );
	$f = fn( $k ) => sanitize_text_field( wp_unslash( $_POST[ $k ] ?? '' ) );
	$shop = $f( 'shop' ); $city = $f( 'city' ); $phone = $f( 'phone' ); $type = $f( 'type' );
	if ( ! $shop || ! $phone ) {
		wp_send_json_error( [ 'msg' => 'نام فروشگاه و شماره‌ی تماس را وارد کنید.' ] );
	}
	$to   = sanitize_email( $f( 'to' ) ) ?: get_option( 'admin_email' );
	$body = "درخواست همکاری از سایت:\n\nفروشگاه/شرکت: {$shop}\nشهر: {$city}\nتلفن: {$phone}\nنوع همکاری: {$type}\n";
	wp_mail( $to, 'درخواست همکاری - ' . $shop, $body );
	wp_send_json_success();
}

/* ---------- Elementor ---------- */
add_action( 'elementor/elements/categories_registered', function ( $m ) {
	$m->add_category( 'archen', [ 'title' => 'آرچن', 'icon' => 'eicon-woocommerce' ] );
} );

add_action( 'elementor/widgets/register', function ( $wm ) {
	require_once ARCHEN_W_DIR . 'widgets/base.php';
	$list = [
		'header'        => 'AW_Header',
		'hero'          => 'AW_Hero',
		'marquee'       => 'AW_Marquee',
		'categories'    => 'AW_Categories',
		'products'      => 'AW_Products',
		'configurator'  => 'AW_Configurator',
		'steps'         => 'AW_Steps',
		'dealer'        => 'AW_Dealer',
		'visit'         => 'AW_Visit',
		'footer'        => 'AW_Footer',
		'whatsapp'      => 'AW_Whatsapp',
		'gallery'       => 'AW_Gallery',
		'product-extra' => 'AW_Product_Extra',
		'sticky-cart'   => 'AW_Sticky_Cart',
	];
	foreach ( $list as $file => $class ) {
		require_once ARCHEN_W_DIR . "widgets/{$file}.php";
		$wm->register( new $class() );
	}
} );

/* Load styles in the editor preview too */
add_action( 'elementor/preview/enqueue_styles', function () {
	aw_register_assets();
	wp_enqueue_style( 'aw-front' );
} );
