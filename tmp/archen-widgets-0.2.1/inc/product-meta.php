<?php
/* Card subtitle shown under the product name in Archen product cards. */
defined( 'ABSPATH' ) || exit;

add_action( 'woocommerce_product_options_general_product_data', function () {
	woocommerce_wp_text_input( [
		'id'          => '_aw_subtitle',
		'label'       => 'زیرعنوان کارت',
		'placeholder' => 'مثلاً: سه‌نفره · مخمل',
		'desc_tip'    => true,
		'description' => 'زیر نام محصول در کارت‌های محصول آرچن نمایش داده می‌شود.',
	] );
} );
add_action( 'woocommerce_admin_process_product_object', function ( $product ) {
	if ( isset( $_POST['_aw_subtitle'] ) ) { // phpcs:ignore
		$product->update_meta_data( '_aw_subtitle', sanitize_text_field( wp_unslash( $_POST['_aw_subtitle'] ) ) ); // phpcs:ignore
	}
} );
