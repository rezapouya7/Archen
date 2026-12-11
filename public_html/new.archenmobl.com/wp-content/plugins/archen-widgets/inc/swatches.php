<?php
/**
 * Front end: show swatches instead of variation dropdowns. The native <select>
 * stays in the DOM (hidden) so WooCommerce's variation logic keeps working:
 * only valid combinations remain clickable.
 */
defined( 'ABSPATH' ) || exit;

add_filter( 'woocommerce_dropdown_variation_attribute_options_html', function ( $html, $args ) {
	$tax = $args['attribute'] ?? '';
	// Custom (non-taxonomy) attributes such as «چیدمان»: text buttons instead of a dropdown.
	if ( $tax && ! taxonomy_exists( $tax ) && ! empty( $args['product'] ) && ! empty( $args['options'] ) ) {
		$sel  = (string) ( $args['selected'] ?? '' );
		$name = ! empty( $args['name'] ) ? $args['name'] : 'attribute_' . sanitize_title( $tax );
		$out  = '<div class="archen-sw is-text" role="radiogroup" data-attribute="' . esc_attr( $name ) . '">';
		foreach ( (array) $args['options'] as $o ) {
			$out .= sprintf( '<button type="button" class="archen-sw__b" role="radio" aria-checked="%1$s" data-value="%2$s" title="%2$s" aria-label="%2$s">%3$s</button>', $sel === (string) $o ? 'true' : 'false', esc_attr( $o ), esc_html( $o ) );
		}
		return '<div class="archen-sw-wrap">' . $html . $out . '</div></div>';
	}
	if ( ! in_array( $tax, archen_swatch_taxonomies(), true ) || empty( $args['product'] ) ) {
		return $html;
	}
	$terms = wc_get_product_terms( $args['product']->get_id(), $tax, [ 'fields' => 'all' ] );
	if ( ! $terms ) {
		return $html;
	}
	$options  = array_map( 'strval', (array) ( $args['options'] ?? [] ) );
	$selected = (string) ( $args['selected'] ?? '' );
	$is_round = 'pa_leg' !== $tax;
	$is_text  = 'pa_fabric' === $tax;

	$out = '<div class="archen-sw' . ( $is_text ? ' is-text' : '' ) . ( $is_round ? '' : ' is-square' ) . '" role="radiogroup" data-attribute="' . esc_attr( 'attribute_' . sanitize_title( $tax ) ) . '">';
	foreach ( $terms as $t ) {
		if ( $options && ! in_array( $t->slug, $options, true ) ) {
			continue;
		}
		$img   = (int) get_term_meta( $t->term_id, 'archen_swatch_image', true );
		$col   = (string) get_term_meta( $t->term_id, 'archen_swatch_color', true );
		$fab   = (int) get_term_meta( $t->term_id, 'archen_fabric', true );
		$fab   = $fab ? get_term( $fab ) : null;
		$style = '';
		if ( ! $is_text ) {
			$style = $img ? 'background-image:url(' . esc_url( wp_get_attachment_image_url( $img, 'thumbnail' ) ) . ')' : ( $col ? 'background:' . esc_attr( $col ) : '' );
		}
		$out .= sprintf(
			'<button type="button" class="archen-sw__b" role="radio" aria-checked="%1$s" data-value="%2$s" data-color="%6$s" data-fabric="%7$s" title="%3$s" aria-label="%3$s" style="%4$s">%5$s</button>',
			$selected === $t->slug ? 'true' : 'false',
			esc_attr( $t->slug ),
			esc_attr( $t->name ),
			$style,
			$is_text || ( ! $img && ! $col ) ? esc_html( $t->name ) : '',
			esc_attr( $col ),
			esc_attr( $fab && ! is_wp_error( $fab ) ? $fab->slug : '' )
		);
	}
	$out .= '</div>';
	if ( 'pa_color' === $tax ) {
		$out .= '<p class="archen-sw-hint">برای دیدن رنگ‌ها، اول جنس پارچه را انتخاب کنید.</p>';
	}
	return '<div class="archen-sw-wrap">' . $html . $out . '</div>';
}, 20, 2 );

add_action( 'wp_enqueue_scripts', function () {
	if ( ! function_exists( 'is_product' ) || ( ! is_product() && ! is_front_page() ) ) {
		return;
	}
	wp_enqueue_style( 'archen-swatches', ARCHEN_W_URL . 'assets/swatches.css', [], ARCHEN_W_VER . '.' . filemtime( ARCHEN_W_DIR . 'assets/swatches.css' ) );
	wp_enqueue_script( 'archen-swatches', ARCHEN_W_URL . 'assets/swatches.js', [ 'jquery', 'wc-add-to-cart-variation' ], ARCHEN_W_VER . '.' . filemtime( ARCHEN_W_DIR . 'assets/swatches.js' ), true );
	$product = wc_get_product( get_queried_object_id() );
	wp_localize_script( 'archen-swatches', 'archenSw', [
		'baseImage' => $product ? (int) $product->get_image_id() : 0,
		'rc'        => json_decode( (string) get_post_meta( get_queried_object_id(), 'archen_recolor', true ), true ),
		'noPhoto'   => 'عکس این ترکیب هنوز آماده نیست؛ عکس پایه‌ی مدل نمایش داده می‌شود.',
	] );
} );

/* Keep variation data inline so swatches can jump to valid combinations. */
add_filter( 'woocommerce_ajax_variation_threshold', fn() => 150 );


/* v0.5: products without a price (e.g. bedroom sets): keep wood swatches usable, show "call for price". */
function archen_no_price( $p ) { return $p && '' === (string) $p->get_price(); }
add_filter( 'woocommerce_variation_is_visible', function ( $visible, $vid, $pid, $variation ) {
	return $visible || archen_no_price( $variation );
}, 10, 4 );
add_filter( 'woocommerce_variation_is_active', function ( $active, $variation ) {
	return $active || archen_no_price( $variation );
}, 10, 2 );
add_filter( 'woocommerce_available_variation', function ( $data, $product, $variation ) {
	if ( archen_no_price( $variation ) ) {
		$data['price_html']            = '<span class="price">برای استعلام قیمت تماس بگیرید</span>';
		$data['availability_html']     = '';
		$data['is_purchasable']        = false;
		$data['variation_is_visible']  = true;
		$data['variation_is_active']   = true;
	}
	return $data;
}, 10, 3 );
add_filter( 'woocommerce_get_price_html', function ( $html, $product ) {
	return ( '' === $html && $product && '' === (string) $product->get_price() ) ? '<span class="price">برای استعلام قیمت تماس بگیرید</span>' : $html;
}, 10, 2 );
