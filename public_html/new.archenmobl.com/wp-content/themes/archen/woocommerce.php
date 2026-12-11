<?php
defined( 'ABSPATH' ) || exit;
get_header();
$location = is_singular( 'product' ) ? 'single' : 'archive';
if ( ! function_exists( 'elementor_theme_do_location' ) || ! elementor_theme_do_location( $location ) ) {
	echo '<div class="archen-fallback">';
	woocommerce_content();
	echo '</div>';
}
get_footer();
