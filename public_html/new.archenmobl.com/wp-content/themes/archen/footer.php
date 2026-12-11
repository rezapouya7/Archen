<?php defined( 'ABSPATH' ) || exit; ?>
</main>
<?php
if ( ! function_exists( 'elementor_theme_do_location' ) || ! elementor_theme_do_location( 'footer' ) ) {
	echo '<footer class="archen-fallback">© ' . esc_html( get_bloginfo( 'name' ) ) . '</footer>';
}
wp_footer();
?>
</body>
</html>
