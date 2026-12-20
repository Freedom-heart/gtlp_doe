function [I_tot] = MergeCells(Nx,xSepSize,ySepSize,markerWidth,pixelSize,pattern_cells)

% 行列补空
Nx_pad = mod(-length(pattern_cells),Nx);
pattern_cells = [pattern_cells,repmat({[]},1,Nx_pad)];
Ny = length(pattern_cells)/Nx;

% h/v & spacer
h_spacer_cells = repmat({cast([],class(pattern_cells{1}))},1,Nx-1);
v_spacer_cells = repmat({cast([],class(pattern_cells{1}))},1,Ny-1);

% 找出最大尺寸[y_max,x_max]
y_max = zeros(1,Ny);
x_max = zeros(1,Nx);
% reshape
pattern_cells = reshape(pattern_cells,[Nx,Ny])';
for ii = 1:size(pattern_cells,1)
    for kk = 1:size(pattern_cells,2)
        sz  =size(pattern_cells{ii,kk});
        if(sz(1)>y_max(ii))
            y_max(ii) = sz(1);
        end
    end
end
for kk = 1:size(pattern_cells,2)
    for ii = 1:size(pattern_cells,1)
        sz  =size(pattern_cells{ii,kk});
        if(sz(2)>x_max(kk))
            x_max(kk) = sz(2);
        end
    end
end
% 补零，统一尺寸
for ii = 1:size(pattern_cells,1)
    for kk = 1:size(pattern_cells,2)
        % patterns
        pat_pre = ceil(([y_max(ii),x_max(kk)]-size(pattern_cells{ii,kk}))/2);
        pat_post = [y_max(ii),x_max(kk)] - (pat_pre+size(pattern_cells{ii,kk}));
        pattern_cells{ii,kk} = padarray(pattern_cells{ii,kk},pat_pre,0,'pre');
        pattern_cells{ii,kk} = padarray(pattern_cells{ii,kk},pat_post,0,'post');
    end
end
for kk = 1:Nx
    % horizontal spacer
    if xSepSize>pixelSize/2 && kk>1
        h_spacer_cells{kk-1} = zeros(size(pattern_cells{1,kk},1),round(xSepSize/pixelSize));
    end
end
% 直接无缝合并
if xSepSize<pixelSize/2 && ySepSize<pixelSize/2
    I_tot = cell2mat(pattern_cells);
    return
elseif length(pattern_cells)==1
    I_tot = pattern_cells{1};
    return
end
% 水平合并
h_tmp_cells = repmat({cast([],class(pattern_cells{1}))},1,size(pattern_cells,2)+length(h_spacer_cells));
v_tmp_cells = repmat({cast([],class(pattern_cells{1}))},size(pattern_cells,1)+length(v_spacer_cells),1);
for ii=1:Ny
    h_tmp_cells(1:2:end)=pattern_cells(ii,:);
    h_tmp_cells(2:2:end)=h_spacer_cells;
    v_tmp_cells{ii*2-1} = cell2mat(h_tmp_cells);
    % vertical spacer
    if ySepSize>pixelSize/2 && ii>1
        v_spacer_tmp = zeros(round(ySepSize/2/pixelSize),size(v_tmp_cells{ii*2-1},2));
        if markerWidth>pixelSize && ii>1
            v_spacer_cells{ii-1} = 255*ones(round(markerWidth/pixelSize),size(pattern_cells{kk},2));
            y_mk = size(v_spacer_cells{ii-1},1);
            mk_pre = ceil(([y_mk,x_max]-size(v_spacer_cells{ii-1}))/2);
            mk_post = [y_mk,x_max] - (mk_pre+size(v_spacer_cells{ii-1}));
            v_spacer_cells{ii-1} = padarray(v_spacer_cells{ii-1},mk_pre,0,'pre');
            v_spacer_cells{ii-1} = padarray(v_spacer_cells{ii-1},mk_post,0,'post');
        end
        v_spacer_cells{ii-1} = [v_spacer_tmp;v_spacer_cells{ii-1};v_spacer_tmp];
    end
end
clear pattern_cells
% 垂直合并
for ii=1:Ny-1
    % vertical spacer
    v_tmp_cells{ii*2} = v_spacer_cells{ii};
end
I_tot = cell2mat(v_tmp_cells);
end