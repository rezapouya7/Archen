<?php
/**
 * Plugin Name: Archen Widgets
 * Description: ویجت‌های اختصاصی المنتور و نمونه‌رنگ تصویری پارچه، رنگ و پایه برای سایت مبل آرچن.
 * Version: 0.2.2
 * Author: گروه فنی مهندسی همبروب
 * Author URI: https://hamberweb.com
 * Requires at least: 6.5
 * Requires PHP: 8.1
 * Requires Plugins: woocommerce
 * Text Domain: archen-widgets
 */
defined( 'ABSPATH' ) || exit;

const ARCHEN_W_VER  = '0.2.2';
define( 'ARCHEN_W_DIR', plugin_dir_path( __FILE__ ) );
define( 'ARCHEN_W_URL', plugin_dir_url( __FILE__ ) );

/** Attributes rendered as swatches (global WooCommerce attributes). */
function archen_swatch_taxonomies(): array {
	return apply_filters( 'archen_swatch_taxonomies', [ 'pa_fabric', 'pa_color', 'pa_leg' ] );
}

require_once ARCHEN_W_DIR . 'inc/term-meta.php';
require_once ARCHEN_W_DIR . 'inc/swatches.php';
require_once ARCHEN_W_DIR . 'inc/product-meta.php';
require_once ARCHEN_W_DIR . 'inc/elementor.php';

add_action( 'rest_api_init', function () { register_rest_route( 'archen/v1', '/diag', [ 'methods' => 'GET', 'permission_callback' => function () { return current_user_can( 'manage_options' ); }, 'callback' => function () { $o = function_exists( 'opcache_get_status' ) ? @opcache_get_status( false ) : null; return [ 'opcache_fn' => function_exists( 'opcache_get_status' ), 'opcache' => $o ? [ 'enabled' => $o['opcache_enabled'], 'mem' => $o['memory_usage'], 'hits' => $o['opcache_statistics']['hits'] ?? null, 'cached' => $o['opcache_statistics']['num_cached_scripts'] ?? null ] : $o, 'ini' => ini_get( 'opcache.enable' ), 'time' => timer_stop( 0, 3 ), 'files' => count( get_included_files() ), 'mem_peak' => memory_get_peak_usage(), 'sapi' => php_sapi_name(), 'oc' => wp_using_ext_object_cache(), 'autoload' => strlen( serialize( wp_load_alloptions() ) ) ]; } ] ); } );
