<?php
defined( 'ABSPATH' ) || exit;
use Elementor\Controls_Manager as CM;

class AW_Configurator extends AW_Base {
	public function get_name() { return 'aw-configurator'; }
	public function get_title() { return 'آرچن: مبل خودت رو بچین'; }
	public function get_icon() { return 'eicon-image-before-after'; }

	protected function register_controls() {
		$this->sec();
		$this->head_controls( 'custom', 'سفارش اختصاصی', 'مبل خودتان را <em>طراحی کنید</em>', 'مدل، پارچه و پایه را انتخاب کنید؛ تصویر همان ترکیب را می‌بینید و می‌توانید برای استعلام بفرستید یا مستقیم سفارش بدهید.' );
		$opts = [];
		foreach ( get_posts( [ 'post_type' => 'product', 'numberposts' => 200, 'post_status' => 'publish', 'tax_query' => [ [ 'taxonomy' => 'product_type', 'field' => 'slug', 'terms' => 'variable' ] ] ] ) as $p ) {
			$opts[ (string) $p->ID ] = $p->post_title;
		}
		$this->add_control( 'models', [ 'label' => 'مدل‌ها (محصولات متغیر)', 'type' => CM::SELECT2, 'multiple' => true, 'options' => $opts, 'default' => [], 'description' => 'خالی = چهار محصول متغیر اول. رنگ‌ها، پایه‌ها و عکس‌ها از تنوع‌های همان محصول خوانده می‌شوند.' ] );
		$this->txt( 'color_tax', 'ویژگی رنگ', 'pa_color' );
		$this->txt( 'leg_tax', 'ویژگی پایه', 'pa_leg' );
		$this->txt( 'l_model', 'عنوان «مدل»', 'مدل' );
		$this->txt( 'l_color', 'عنوان «پارچه و رنگ»', 'پارچه و رنگ' );
		$this->txt( 'l_leg', 'عنوان «پایه»', 'پایه' );
		$this->txt( 'b_order', 'دکمه‌ی سفارش', 'سفارش همین ترکیب' );
		$this->txt( 'b_wa', 'دکمه‌ی واتساپ', 'استعلام در واتساپ' );
		$this->txt( 'nophoto', 'پیام نبودِ عکس ترکیب', 'عکس این ترکیب هنوز آماده نیست؛ عکس پایه‌ی مدل و نام پارچه نمایش داده می‌شود.', 'area' );
		$this->end_controls_section();
	}

	private function data( array $s ): array {
		$ids = array_filter( array_map( 'absint', (array) $s['models'] ) );
		if ( ! $ids ) {
			$ids = wc_get_products( [ 'type' => 'variable', 'limit' => 4, 'status' => 'publish', 'return' => 'ids' ] );
		}
		$ct = $s['color_tax'] ?: 'pa_color';
		$lt = $s['leg_tax'] ?: 'pa_leg';
		$terms = [];
		$term  = function ( $tax, $slug ) use ( &$terms, $ct ) {
			$k = $tax . ':' . $slug;
			if ( ! isset( $terms[ $k ] ) ) {
				$t = get_term_by( 'slug', $slug, $tax );
				$n = $t ? $t->name : $slug;
				if ( $t && $tax === $ct ) {
					$f = (int) get_term_meta( $t->term_id, 'archen_fabric', true );
					$ft = $f ? get_term( $f ) : null;
					if ( $ft && ! is_wp_error( $ft ) ) { $n = $ft->name . ' ' . $n; }
				}
				$terms[ $k ] = [ 'n' => $n, 'bg' => $t ? aw_term_bg( $t->term_id ) : '#e5ebf0', 'h' => $t ? (string) get_term_meta( $t->term_id, 'archen_swatch_color', true ) : '', 'f' => ( $t && $tax === $ct && ! empty( $ft ) && ! is_wp_error( $ft ) ) ? $ft->name : '' ];
			}
			return $slug;
		};
		$models = [];
		foreach ( $ids as $id ) {
			$p = wc_get_product( $id );
			if ( ! $p || ! $p->is_type( 'variable' ) ) { continue; }
			$vars = [];
			$allc = wc_get_product_terms( $id, $ct, [ 'fields' => 'slugs' ] );
			foreach ( $p->get_children() as $vid ) {
				$v = wc_get_product( $vid );
				if ( ! $v || ! $v->is_purchasable() ) { continue; }
				$a = $v->get_attributes();
				$c = (string) ( $a[ $ct ] ?? '' );
				$l = (string) ( $a[ $lt ] ?? '' );
				$cs = '' !== $c ? [ $c ] : $allc;
				if ( ! $cs ) { continue; }
				$own = (int) $v->get_image_id( 'edit' );
				foreach ( $cs as $cc ) {
					$aa = array_map( 'strval', $a );
					$aa[ $ct ] = $cc;
					$vars[] = [
						'c'   => $term( $ct, $cc ),
						'l'   => '' !== $l ? $term( $lt, $l ) : '',
						'a'   => $aa,
						'img' => $own ? wp_get_attachment_image_url( $own, 'large' ) : '',
					];
				}			}
			if ( ! $vars ) { continue; }
			$models[] = [
				'n'    => $p->get_name(),
				'url'  => $p->get_permalink(),
				'base' => wp_get_attachment_image_url( $p->get_image_id(), 'large' ) ?: wc_placeholder_img_src( 'large' ),
				'rc'   => json_decode( (string) get_post_meta( $id, 'archen_recolor', true ), true ) ?: null,
				'vars' => $vars,
			];
		}
		return [ 'models' => $models, 'terms' => $terms, 'ct' => $ct, 'lt' => $lt, 'nophoto' => $s['nophoto'] ];
	}

	protected function render() {
		$s = $this->get_settings_for_display();
		if ( ! function_exists( 'wc_get_products' ) ) { return; }
		$d = $this->data( $s );
		echo '<div class="aw"><section' . $this->anchor( $s ) . '><div class="in cgrid aw-cfg" data-cfg="' . esc_attr( wp_json_encode( $d ) ) . '">'; // phpcs:ignore
		if ( ! $d['models'] ) {
			echo '<p class="sub">برای این بخش حداقل یک محصول متغیر با رنگ و پایه لازم است.</p></div></section></div>';
			return;
		}
		$m0 = $d['models'][0];
		?>
		<div class="cmedia rv l"><div class="ph stage"><img src="<?php echo esc_url( $m0['vars'][0]['img'] ?: $m0['base'] ); ?>" alt="<?php echo esc_attr( $m0['n'] ); ?>"></div><div class="nophoto" hidden></div><div class="fabchip"><i></i><span></span></div></div>
		<div class="rv r">
			<?php if ( $s['tag'] ) : ?><span class="tag"><?php echo esc_html( $s['tag'] ); ?></span><?php endif; ?>
			<h2><?php echo aw_kses( $s['title'] ); // phpcs:ignore ?></h2>
			<?php if ( $s['sub'] ) : ?><p class="sub"><?php echo esc_html( $s['sub'] ); ?></p><?php endif; ?>
			<div class="opt"><h4><?php echo esc_html( $s['l_model'] ); ?></h4><div class="seg" data-k="m"></div></div>
			<div class="opt"><h4><?php echo esc_html( $s['l_color'] ); ?> <span data-n="c"></span></h4><div class="sws" data-k="c"></div></div>
			<div class="opt"><h4><?php echo esc_html( $s['l_leg'] ); ?> <span data-n="l"></span></h4><div class="sws legs" data-k="l"></div></div>
			<div class="summary"></div>
			<div class="row"><a class="btn aw-cfg-order" href="#"><?php echo esc_html( $s['b_order'] ); ?> <span class="ar">←</span></a><a class="btn ghost aw-cfg-wa" href="#" target="_blank" rel="noopener"><?php echo esc_html( $s['b_wa'] ); ?></a></div>
		</div>
		</div></section></div>
		<?php
	}
}
