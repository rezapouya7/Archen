<?php
defined( 'ABSPATH' ) || exit;
get_header();
if ( ! function_exists( 'elementor_theme_do_location' ) || ! elementor_theme_do_location( 'single' ) ) {
	while ( have_posts() ) {
		the_post();
		the_content();
	}
}
get_footer();
