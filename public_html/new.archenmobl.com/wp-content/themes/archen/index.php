<?php
defined( 'ABSPATH' ) || exit;
get_header();
$location = is_singular() ? 'single' : 'archive';
if ( ! function_exists( 'elementor_theme_do_location' ) || ! elementor_theme_do_location( $location ) ) {
	echo '<div class="archen-fallback">';
	if ( have_posts() ) {
		while ( have_posts() ) {
			the_post();
			echo '<article><h1>' . esc_html( get_the_title() ) . '</h1>';
			the_content();
			echo '</article>';
		}
	}
	echo '</div>';
}
get_footer();
