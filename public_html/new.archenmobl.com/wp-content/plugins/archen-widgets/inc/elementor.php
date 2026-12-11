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
	$id = is_array( $media ) ? (int) ( $media['id'] ?? 0 ) : 0;
	if ( $id && ( $l = wp_get_attachment_image_url( $id, 'large' ) ) ) {
		$set = wp_get_attachment_image_srcset( $id, 'large' );
		return sprintf( '<img src="%s"%s alt="%s" %s>', esc_url( $l ), $set ? ' srcset="' . esc_attr( $set ) . '" sizes="(max-width: 768px) 100vw, 50vw"' : '', esc_attr( $alt ), $attrs );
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
	$to_nonce = sanitize_text_field( wp_unslash( $_POST['to_nonce'] ?? '' ) );
	if ( ! wp_verify_nonce( $to_nonce, 'aw_dealer_recipient|' . sanitize_email( $f( 'to' ) ) ) ) {
		wp_send_json_error( [ 'msg' => 'درخواست نامعتبر است.' ], 403 );
	}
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


/* v0.6: blog single post */
add_filter( 'the_content', function ( $c ) {
	if ( ! is_singular( 'post' ) || ! in_the_loop() || ! is_main_query() ) { return $c; }
	$img  = get_the_post_thumbnail( null, 'large', [ 'class' => 'ab-img' ] );
	$cats = get_the_category_list( '، ' );
	$meta = '<div class="ab-meta">' . esc_html( get_the_date() ) . ( $cats ? ' · ' . $cats : '' ) . ' · زمان مطالعه ' . strtr( (string) max( 1, (int) round( mb_strlen( wp_strip_all_tags( $c ) ) / 1200 ) ), array_combine( str_split( '0123456789' ), [ '۰', '۱', '۲', '۳', '۴', '۵', '۶', '۷', '۸', '۹' ] ) ) . ' دقیقه</div>';
	$back = '<div class="ab-cta"><p>برای مشاوره‌ی رایگان و دیدن نمونه‌ها با ما در تماس باشید.</p><a href="' . esc_url( home_url( '/shop/' ) ) . '">مشاهده‌ی محصولات</a> <a class="ab-sec" href="' . esc_url( home_url( '/blog/' ) ) . '">بازگشت به وبلاگ</a></div>';
	return $meta . $img . '<div class="ab-body">' . $c . '</div>' . $back;
}, 20 );
add_action( 'wp_head', function () {
	if ( ! is_singular( 'post' ) ) { return; }
	echo '<style>.single-post .archen-fallback{max-width:780px;margin:0 auto;padding:40px 20px 70px}.single-post .archen-fallback h1{font-size:34px;line-height:1.5;color:#0f1c2e;margin:0 0 10px}.ab-meta{color:#5b6778;font-size:14px;margin-bottom:22px}.ab-meta a{color:#00a67e;text-decoration:none}.ab-img{width:100%;height:auto;border-radius:22px;margin-bottom:28px}.ab-body{font-size:17px;line-height:2.1;color:#26344a}.ab-body h2{font-size:24px;color:#0f1c2e;margin:34px 0 10px}.ab-body h3{font-size:19px;color:#0f1c2e;margin:24px 0 8px}.ab-body ul{padding-right:22px}.ab-body li{margin-bottom:6px}.ab-cta{margin-top:40px;padding:26px;border-radius:22px;background:#f3faf7;text-align:center}.ab-cta p{margin:0 0 14px;color:#0f1c2e;font-weight:700}.ab-cta a{display:inline-block;padding:10px 22px;border-radius:99px;background:#00a67e;color:#fff;text-decoration:none;margin:4px}.ab-cta a.ab-sec{background:#fff;color:#0f1c2e;border:1px solid #e5ebf0}</style>'; // phpcs:ignore
} );


/* v0.6: jalali date for posts */
function archen_jalali( $ts ) {
	$gy = (int) gmdate( 'Y', $ts ); $gm = (int) gmdate( 'n', $ts ); $gd = (int) gmdate( 'j', $ts );
	$g = [ 0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334 ];
	$gy2 = $gm > 2 ? $gy + 1 : $gy;
	$days = 355666 + ( 365 * $gy ) + intdiv( $gy2 + 3, 4 ) - intdiv( $gy2 + 99, 100 ) + intdiv( $gy2 + 399, 400 ) + $gd + $g[ $gm - 1 ];
	$jy = -1595 + ( 33 * intdiv( $days, 12053 ) ); $days %= 12053;
	$jy += 4 * intdiv( $days, 1461 ); $days %= 1461;
	if ( $days > 365 ) { $jy += intdiv( $days - 1, 365 ); $days = ( $days - 1 ) % 365; }
	$jm = $days < 186 ? 1 + intdiv( $days, 31 ) : 7 + intdiv( $days - 186, 30 );
	$jd = 1 + ( $days < 186 ? $days % 31 : ( $days - 186 ) % 30 );
	$mn = [ 'فروردین', 'اردیبهشت', 'خرداد', 'تیر', 'مرداد', 'شهریور', 'مهر', 'آبان', 'آذر', 'دی', 'بهمن', 'اسفند' ];
	return strtr( $jd . ' ' . $mn[ $jm - 1 ] . ' ' . $jy, [ '0' => '۰', '1' => '۱', '2' => '۲', '3' => '۳', '4' => '۴', '5' => '۵', '6' => '۶', '7' => '۷', '8' => '۸', '9' => '۹' ] );
}
add_filter( 'get_the_date', function ( $the_date, $format, $post ) {
	$p = get_post( $post );
	if ( ! $p || 'post' !== $p->post_type || is_admin() ) { return $the_date; }
	return archen_jalali( (int) get_post_time( 'U', false, $p ) );
}, 10, 3 );
